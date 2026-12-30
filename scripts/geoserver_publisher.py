"""
GeoServer 图层发布脚本
自动将 GeoTIFF 数据发布到 GeoServer
"""

import os
import sys

# 添加项目根目录到路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config

try:
    import requests
    from requests.auth import HTTPBasicAuth
except ImportError:
    print("请安装 requests 库: pip install requests")
    sys.exit(1)


class GeoServerPublisher:
    """GeoServer 发布器类"""

    def __init__(self):
        self.base_url = config.GEOSERVER_URL
        self.workspace = config.GEOSERVER_WORKSPACE
        self.auth = HTTPBasicAuth(
            config.GEOSERVER_USER,
            config.GEOSERVER_PASSWORD
        )
        self.headers = {
            'Content-Type': 'application/json'
        }

    def check_connection(self):
        """
        检查 GeoServer 连接
        """
        try:
            response = requests.get(
                f"{self.base_url}/rest/about/status",
                auth=self.auth,
                timeout=10
            )
            return response.status_code == 200
        except Exception as e:
            print(f"连接失败: {e}")
            return False

    def delete_store(self, store_name):
        """递归强制删除一个 CoverageStore（包括其中的图层）"""
        url = f"{self.base_url}/rest/workspaces/{self.workspace}/coveragestores/{store_name}?recurse=true"
        response = requests.delete(url, auth=self.auth)
        if response.status_code in [200, 204]:
            print(f"  [delete] store 已清除: {store_name}")
            return True
        return False

    def create_workspace(self):
        """
        创建工作区（如果不存在）
        """
        # 检查是否已存在
        check_url = f"{self.base_url}/rest/workspaces/{self.workspace}"
        response = requests.get(check_url, auth=self.auth)

        if response.status_code == 200:
            print(f"工作区 '{self.workspace}' 已存在")
            return True

        # 创建工作区
        url = f"{self.base_url}/rest/workspaces"
        data = {
            "workspace": {
                "name": self.workspace,
                "uri": f"http://{self.workspace}.local"
            }
        }

        response = requests.post(
            url,
            json=data,
            auth=self.auth,
            headers=self.headers
        )

        if response.status_code in [200, 201]:
            print(f"工作区 '{self.workspace}' 创建成功")
            return True
        else:
            print(f"工作区创建失败: {response.text}")
            return False

    def upload_to_geoserver(self, store_name, tiff_path):
        """把 GeoTIFF 上传到 GeoServer 数据目录 <DATA_DIR>/<workspace>/<store>/<store>.tiff"""
        with open(tiff_path, 'rb') as f:
            payload = f.read()
        upload_path = f"data/{self.workspace}/{store_name}/{store_name}.tiff"
        url = f"{self.base_url}/rest/resource/{upload_path}"
        headers = {'Content-Type': 'image/tiff'}
        # 使用 ?overwrite=true 强制覆盖已存在的同名文件
        response = requests.put(url, data=payload, auth=self.auth, headers=headers,
                                params={'overwrite': 'true'})
        return response.status_code in [200, 201]

    def create_coverage_store(self, store_name, tiff_path):
        """
        创建 Coverage Store（GeoTIFF 数据源）
        先把 TIF 上传到 GeoServer 数据目录，再用相对路径创建 store
        """
        upload_ok = self.upload_to_geoserver(store_name, tiff_path)
        if not upload_ok:
            print(f"  [upload] {store_name} 上传失败")
            return False

        url = f"{self.base_url}/rest/workspaces/{self.workspace}/coveragestores"
        relative_url = f"file:data/{self.workspace}/{store_name}/{store_name}.tiff"

        data = {
            "coverageStore": {
                "name": store_name,
                "type": "GeoTIFF",
                "url": relative_url,
                "workspace": {"name": self.workspace},
                "enabled": True,
                "description": f"气象数据 - {store_name}"
            }
        }

        response = requests.post(
            url,
            json=data,
            auth=self.auth,
            headers=self.headers
        )

        if response.status_code in [200, 201]:
            print(f"Coverage Store '{store_name}' 创建成功")
            return True
        elif response.status_code == 405:
            # 已存在，强制启用
            enable_url = f"{self.base_url}/rest/workspaces/{self.workspace}/coveragestores/{store_name}.json"
            requests.put(enable_url, json={"coverageStore": {"name": store_name, "enabled": True}},
                         auth=self.auth, headers=self.headers)
            print(f"Coverage Store '{store_name}' 已存在（已启用）")
            return True
        else:
            print(f"Coverage Store 创建失败: {response.status_code} {response.text[:200]}")
            return False

    def publish_layer(self, store_name, layer_name):
        """
        发布图层
        """
        url = f"{self.base_url}/rest/workspaces/{self.workspace}/coveragestores/{store_name}/coverages"

        data = {
            "coverage": {
                "name": layer_name,
                "nativeName": layer_name,
                "title": f"气象数据 - {layer_name}",
                "description": f"发布的气象数据图层"
            }
        }

        response = requests.post(
            url,
            json=data,
            auth=self.auth,
            headers=self.headers
        )

        if response.status_code in [200, 201]:
            print(f"图层 '{layer_name}' 发布成功")
            return True
        else:
            print(f"图层发布失败: {response.text}")
            return False

    def publish_geotiff(self, tiff_path):
        """
        发布 GeoTIFF 文件为图层
        """
        # 从文件名提取图层名
        filename = os.path.basename(tiff_path)
        # 移除扩展名
        name_without_ext = os.path.splitext(filename)[0]
        # 保持原始名称，只替换不能用于图层名的字符
        # 不再将 _ 替换为 :，因为前端期望的是 temperature 而不是 temperature:2m
        layer_name = name_without_ext
        store_name = layer_name

        print(f"\n发布 GeoTIFF: {tiff_path}")
        print(f"图层名称: {layer_name}")

        # 创建 Coverage Store
        if not self.create_coverage_store(store_name, tiff_path):
            return False

        # 发布图层
        if not self.publish_layer(store_name, layer_name):
            return False

        return True

    def find_geotiff_files(self):
        """
        查找所有合法的气象数据 GeoTIFF 文件
        只发布属于 GFS 变量与派生变量的 *_fXXX.tiff 与无后缀 *.tiff 文件
        跳过 test_*.tif、real_*.tif、*_final.tif 等调试产物
        """
        valid_prefixes = tuple(list(config.GFS_VARIABLES.keys()) + list(config.DERIVED_VARIABLES.keys()))
        files = []
        for f in os.listdir(config.PROCESSED_DATA_DIR):
            if not (f.endswith('.tiff') or f.endswith('.tif')):
                continue
            stem = f.rsplit('.', 1)[0]
            matches = any(stem == name or stem.startswith(name + '_') for name in valid_prefixes)
            if not matches:
                continue
            files.append(os.path.join(config.PROCESSED_DATA_DIR, f))
        return sorted(files)

    def publish_all_layers(self, tiff_files=None):
        """
        发布所有 GeoTIFF 图层
        """
        print("=" * 50)
        print("开始发布图层到 GeoServer")
        print("=" * 50)

        # 检查连接
        if not self.check_connection():
            print("无法连接到 GeoServer，请检查配置")
            return False

        # 创建工作区
        if not self.create_workspace():
            print("工作区创建失败")
            return False

        # 查找文件
        if tiff_files is None:
            tiff_files = self.find_geotiff_files()

        if not tiff_files:
            print("未找到 GeoTIFF 文件，请先运行数据处理脚本")
            return False

        print(f"找到 {len(tiff_files)} 个 GeoTIFF 文件")

        results = []
        for tiff_path in tiff_files:
            self.delete_store(os.path.splitext(os.path.basename(tiff_path))[0])
            success = self.publish_geotiff(tiff_path)
            if not success:
                return False
            results.append(success)

        print("\n" + "=" * 50)
        print("发布完成！")
        print("=" * 50)

        success_count = sum(results)
        print(f"成功: {success_count}/{len(results)}")

        return all(results)


def main():
    """主函数"""
    print("GeoServer 图层发布工具")
    print("=" * 50)

    publisher = GeoServerPublisher()
    publisher.publish_all_layers()

    print("\n图层预览地址:")
    print(f"{config.GEOSERVER_URL}/web/?workspace={config.GEOSERVER_WORKSPACE}")


if __name__ == "__main__":
    main()
