"""
GRIB 数据处理脚本
将 GRIB 格式转换为 GeoTIFF 格式
使用 GDAL (通过 rasterio) 替代 pygrib
"""

import os
import sys

# 添加项目根目录到路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config

try:
    import numpy as np
    import rasterio
except ImportError as e:
    print(f"缺少必要的库: {e}")
    print("请先安装依赖: pip install -r requirements.txt")
    sys.exit(1)


class GRIBProcessor:
    """GRIB 数据处理器 - 使用 GDAL 替代 pygrib"""

    def __init__(self):
        self.raw_dir = config.RAW_DATA_DIR
        self.output_dir = config.PROCESSED_DATA_DIR

    def convert_grib_to_geotiff_rasterio(self, grib_path, output_path, band_index=1, variable_name=None):
        """Crop on native grid boundaries and preserve the original pixel transform."""
        from rasterio.windows import Window, from_bounds
        try:
            with rasterio.open(grib_path) as src:
                limits = from_bounds(config.LON_MIN, config.LAT_MIN, config.LON_MAX,
                                     config.LAT_MAX, src.transform)
                window = limits.round_offsets().round_lengths().intersection(Window(0,0,src.width,src.height))
                values = src.read(band_index, window=window, masked=True).astype("float32").filled(np.nan)
                unit = src.tags(band_index).get("GRIB_UNIT")
                if unit == "[Pa]":
                    values /= 100
                elif unit == "[K]":
                    values -= 273.15
                with rasterio.open(output_path, "w", driver="GTiff", count=1,
                                   width=values.shape[1], height=values.shape[0], crs=src.crs,
                                   transform=src.window_transform(window), dtype="float32",
                                   nodata=np.nan, compress="lzw") as dst:
                    dst.write(values, 1)
            return True
        except (OSError, ValueError, rasterio.errors.RasterioError) as error:
            print(f"转换失败 {grib_path}: {error}")
            return False

    def process_all_variables(self, cycle=None):
        """
        处理所有气象变量
        对 config.FORECAST_HOURS 中的每个预报时次都进行处理
        """
        print("开始处理 GRIB 数据...")
        print(f"预报时次: {len(config.FORECAST_HOURS)} 个")
        print("=" * 50)

        from scripts.data_lifecycle import find_latest_cycle
        cycle = cycle or find_latest_cycle()
        if not cycle:
            return {}
        all_results = {}
        for forecast_hour in config.FORECAST_HOURS:
            print(f"\n>>> 处理预报时次 f{forecast_hour}")
            results = self.process_forecast(forecast_hour, cycle)
            all_results[forecast_hour] = results

        print("\n" + "=" * 50)
        print("处理完成！")
        print("=" * 50)

        for forecast_hour, results in all_results.items():
            success_count = sum(1 for v in results.values() if v)
            print(f"  f{forecast_hour}: {success_count}/{len(results)} 个变量成功")

        return all_results

    def process_forecast(self, forecast_hour, cycle=None):
        """仅转换同一起报批次、同一预报时次的文件。"""
        from scripts.data_lifecycle import find_latest_cycle
        cycle = cycle or find_latest_cycle()
        forecast_code = str(forecast_hour).zfill(3)
        results = {}
        for variable_name, variable in config.GFS_VARIABLES.items():
            if forecast_code == '000' and variable_name == 'precipitation':
                continue
            source = os.path.join(self.raw_dir,
                f"gfs_{variable_name}_{variable['level']}_{cycle}_f{forecast_code}.grib2")
            if not os.path.isfile(source):
                results[variable_name] = False
                continue
            output_path = os.path.join(self.output_dir, f"{variable_name}_f{forecast_code}.tiff")
            success = self.convert_grib_to_geotiff_rasterio(
                source,
                output_path,
                band_index=1,
                variable_name=variable_name
            )
            results[variable_name] = success
        # 派生变量：基于已生成的 wind_u / wind_v 计算 wind_speed
        for derived_name, derived_cfg in config.DERIVED_VARIABLES.items():
            output_name = f"{derived_name}_f{forecast_code}.tiff"
            output_path = os.path.join(self.output_dir, output_name)
            results[derived_name] = (all(results.get(src) for src in derived_cfg["sources"])
                                     and self._compute_derived(derived_name, derived_cfg, output_path))

        return results

    def _compute_derived(self, name, cfg, output_path):
        """根据 sources 中列出的栅格合成派生变量"""
        import re
        import rasterio
        match = re.search(r'_f(\d{3})\.', os.path.basename(output_path))
        if not match:
            return False
        forecast_code = match.group(1)
        source_paths = {}
        for src_name in cfg.get('sources', []):
            src_path = os.path.join(self.output_dir, f"{src_name}_f{forecast_code}.tiff")
            if not os.path.exists(src_path):
                print(f"  [派生] {name}: 缺少源 {src_name}")
                return False
            source_paths[src_name] = src_path

        try:
            with rasterio.open(source_paths['wind_u']) as u_ds, \
                 rasterio.open(source_paths['wind_v']) as v_ds:
                u = u_ds.read(1).astype(np.float32)
                v = v_ds.read(1).astype(np.float32)
                u_nodata = u_ds.nodata
                v_nodata = v_ds.nodata
                transform = u_ds.transform
                crs = u_ds.crs
                profile = u_ds.profile.copy()

                mask = np.zeros_like(u, dtype=bool)
                if u_nodata is not None and not (isinstance(u_nodata, float) and np.isnan(u_nodata)):
                    mask |= (u == u_nodata)
                if v_nodata is not None and not (isinstance(v_nodata, float) and np.isnan(v_nodata)):
                    mask |= (v == v_nodata)

                speed = np.sqrt(u ** 2 + v ** 2)
                speed = np.where(mask, np.nan, speed)

            profile.update(dtype=rasterio.float32, nodata=np.nan, compress='lzw')
            with rasterio.open(output_path, 'w', **profile) as dst:
                dst.write(speed.astype(rasterio.float32), 1)
            print(f"  [派生] {name} f{forecast_code} 合成成功")
            return True
        except Exception as e:
            print(f"  [派生] {name} f{forecast_code} 合成失败: {e}")
            return False


def main():
    """主函数"""
    print("GRIB 数据处理器")
    print("=" * 50)

    processor = GRIBProcessor()
    processor.process_all_variables()


if __name__ == "__main__":
    main()
