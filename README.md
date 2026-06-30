# LanProxy Windows

基于 [LanProxy Linux 版](../lan-proxy) 的 Windows 11 全局代理客户端，采用 **GUI + Windows Service + sing-box** 三层架构。

## 架构

| 层 | 组件 | 职责 |
|----|------|------|
| GUI | `LanProxy.exe` / `lanproxy-gui` | 节点管理、启停、状态、日志、系统托盘 |
| Service | `LanProxyService` | 管理员操作：sing-box 启停、写配置、系统代理、TUN |
| Core | `sing-box.exe` + `wintun.dll` | 实际代理流量 |

## 目录结构

```text
lanproxy-windows/
  lanproxy/          # CLI 与共享逻辑
  service/           # Windows 服务
  gui/               # PySide6 界面
  resources/         # sing-box.exe, wintun.dll, icons/
  scripts/           # install.ps1, uninstall.ps1
```

## 代理模式

- **mixed（默认）**：`mixed` inbound + `set_system_proxy`，写入 Windows 系统代理
- **tun**：TUN 全局模式，需 `wintun.dll`，以管理员服务运行 sing-box

## 准备资源

1. 从 [sing-box releases](https://github.com/SagerNet/sing-box/releases) 下载 Windows amd64 包
2. 将 `sing-box.exe` 放入 `resources/`
3. TUN 模式：从 [Wintun](https://www.wintun.net/) 获取 `wintun.dll` 放入 `resources/`

## 一键安装（推荐）

**无需配置 PowerShell 执行策略**，双击即可：

1. 双击 **`安装 LanProxy.bat`**（会弹出 UAC，点「是」）
2. 等待黑色窗口显示 **「安装完成」**
3. 双击 **`启动 GUI.bat`** 或桌面快捷方式 **LanProxy**

卸载：双击 **`卸载 LanProxy.bat`**

安装程序会自动完成：
- 创建虚拟环境并安装依赖
- 注册并启动 `LanProxyService` Windows 服务
- 初始化数据目录
- 创建桌面/开始菜单快捷方式

## 开发环境

```powershell
cd lanproxy-windows
python -m venv .venv
.\.venv\Scripts\pip install -e ".[gui]"

# 以管理员注册并启动服务（开发）
python service\LanProxyService.py install
python service\LanProxyService.py start

# CLI
.\.venv\Scripts\lanproxy init
.\.venv\Scripts\lanproxy import "vmess://..."
.\.venv\Scripts\lanproxy start
.\.venv\Scripts\lanproxy status

# GUI
.\.venv\Scripts\lanproxy-gui
```

## 正式安装

```powershell
# 管理员 PowerShell
Set-ExecutionPolicy -Scope Process Bypass
.\scripts\install.ps1
```

卸载：

```powershell
.\scripts\uninstall.ps1          # 保留节点数据
.\scripts\uninstall.ps1 -Purge   # 删除 %ProgramData%\LanProxy
```

## 命令

```text
lanproxy init
lanproxy import "<url-or-node>"
lanproxy node list [--json]
lanproxy node use <id>
lanproxy node delete <id>
lanproxy start [--mode mixed|tun]
lanproxy stop
lanproxy status
lanproxy logs
lanproxy gui
```

## 数据目录

- 节点与配置：`%ProgramData%\LanProxy\`
- 日志：`%ProgramData%\LanProxy\logs\`

## 与 Linux 版差异

| 项目 | Linux | Windows |
|------|-------|---------|
| 特权层 | systemd + pkexec | Windows Service + 命名管道 IPC |
| 全局代理 | TUN (lanproxy0) | mixed + 系统代理，或 TUN + Wintun |
| 安装 | `install.sh` | `install.ps1` |

节点解析逻辑复用 Linux 版 `lanproxy/internal/`（vmess/vless/trojan/ss + Clash 订阅）。

MIT License
