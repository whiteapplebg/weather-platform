"""
Upload SLD styles to GeoServer and apply to weather layers.
"""
import os
import sys
import re
import requests
from requests.auth import HTTPBasicAuth

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import config

auth = HTTPBasicAuth(config.GEOSERVER_USER, config.GEOSERVER_PASSWORD)
WORKSPACE = config.GEOSERVER_WORKSPACE
BASE = config.GEOSERVER_URL

# SLD file → variable mapping
STYLE_FILES = {
    'temperature': 'temperature_sld.xml',
    'pressure': 'pressure_sld.xml',
    'precipitation': 'precipitation_sld.xml',
    'humidity': 'humidity_sld.xml',
    'clouds': 'clouds_sld.xml',
    'wind_speed': 'wind_sld.xml',
}


def upload_style(variable, sld_path):
    """Upload a workspace-scoped SLD style."""
    style_name = variable  # 使用相同名称便于匹配
    url = f'{BASE}/rest/workspaces/{WORKSPACE}/styles'
    with open(sld_path, 'r', encoding='utf-8') as f:
        sld_body = f.read()
    headers = {'Content-Type': 'application/vnd.ogc.sld+xml'}
    params = {'name': style_name}
    # 先尝试创建（可能已存在返回 405）
    r = requests.post(url, data=sld_body.encode('utf-8'), auth=auth,
                      headers=headers, params=params)
    if r.status_code in (200, 201):
        print(f'  [style] {style_name} 已创建')
        return True
    if r.status_code == 405 or 'already exists' in r.text.lower():
        # 已存在，更新
        url2 = f'{BASE}/rest/workspaces/{WORKSPACE}/styles/{style_name}'
        r2 = requests.put(url2, data=sld_body.encode('utf-8'), auth=auth,
                          headers=headers)
        if r2.status_code in (200, 201):
            print(f'  [style] {style_name} 已更新')
            return True
        print(f'  [style] {style_name} 更新失败 {r2.status_code}')
        return False
    print(f'  [style] {style_name} 创建失败 {r.status_code} {r.text[:200]}')
    return False


def assign_style_to_layer(layer_name, style_name):
    """Set default style of a layer."""
    url = f'{BASE}/rest/layers/{WORKSPACE}:{layer_name}'
    payload = {'layer': {'defaultStyle': {'name': f'{WORKSPACE}:{style_name}'}}}
    r = requests.put(url, json=payload, auth=auth,
                     headers={'Content-Type': 'application/json'})
    if r.status_code == 200:
        return True
    print(f'  [layer] {layer_name} 样式关联失败 {r.status_code} {r.text[:200]}')
    return False


def main():
    styles_dir = os.path.join(config.PROJECT_ROOT, 'styles')

    # 1. Upload styles
    print('上传 SLD 样式...')
    for variable, filename in STYLE_FILES.items():
        sld_path = os.path.join(styles_dir, filename)
        if not os.path.exists(sld_path):
            print(f'  [skip] 找不到 {sld_path}')
            continue
        upload_style(variable, sld_path)

    # 2. List all weather layers and assign styles by variable prefix
    print('\n关联图层样式...')
    r = requests.get(f'{BASE}/rest/layers.json', auth=auth)
    layers = r.json().get('layers', {}).get('layer', [])
    weather_layers = [l['name'] for l in layers if l.get('name', '').startswith(f'{WORKSPACE}:')]
    print(f'共 {len(weather_layers)} 个图层')

    assigned = 0
    for full_name in weather_layers:
        layer_name = full_name.split(':', 1)[1]
        # 通过前缀匹配变量
        for variable in STYLE_FILES:
            if layer_name == variable or layer_name.startswith(variable + '_'):
                if assign_style_to_layer(layer_name, variable):
                    assigned += 1
                break

    print(f'已为 {assigned} 个图层设置样式')


if __name__ == '__main__':
    main()
