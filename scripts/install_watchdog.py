"""
创建 Windows 任务计划程序条目，自动每 6 小时运行 main.py --web-update。

用法：
    python install_watchdog.py         # 安装
    python install_watchdog.py --remove # 卸载
"""
import subprocess
import sys
import os

TASK_NAME = "WeatherPlatform_AutoUpdate"
PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def task_exists():
    """检查任务是否已存在"""
    out = subprocess.run(
        ['schtasks', '/Query', '/TN', TASK_NAME],
        capture_output=True, text=True
    )
    return out.returncode == 0


def install():
    if task_exists():
        print(f'任务 "{TASK_NAME}" 已存在，先删除旧的再安装')
        remove()

    python_exe = sys.executable
    main_py = os.path.join(PROJECT_DIR, 'main.py')

    # 每 6 小时运行一次，持续运行（/RI 180 = 每 180 分钟 = 3 小时）
    cmd = [
        'schtasks', '/Create',
        '/TN', TASK_NAME,
        '/TR', f'"{python_exe}" "{main_py}" --web-update',
        '/SC', 'HOURLY',
        '/MO', '6',
        '/ST', '00:05',          # 启动后第一次在 00:05
        '/F'                     # 强制覆盖
    ]
    print('创建任务计划任务...')
    print(' '.join(cmd))
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode == 0:
        print(f'[OK] 任务已创建: {TASK_NAME}')
        print(f'将在每天 00:05, 06:05, 12:05, 18:05 自动运行 main.py --web-update')
    else:
        print(f'[FAIL] 创建失败')
        print(f'  stdout: {result.stdout}')
        print(f'  stderr: {result.stderr}')

    print('\n查看任务: schtasks /Query /TN "%s"' % TASK_NAME)
    print('手动运行: schtasks /Run /TN "%s"' % TASK_NAME)


def remove():
    print(f'删除任务 "{TASK_NAME}"...')
    result = subprocess.run(
        ['schtasks', '/Delete', '/TN', TASK_NAME, '/F'],
        capture_output=True, text=True
    )
    if result.returncode == 0:
        print('[OK] 已删除')
    else:
        print(f'[INFO] {result.stdout or "任务不存在"}')


if __name__ == '__main__':
    if '--remove' in sys.argv:
        remove()
    else:
        install()