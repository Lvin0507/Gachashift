<div align="center">

<img src="assets/gachashift.png" alt="Gachashift" width="160">

# Gachashift

**你睡觉的时候，帮你把游戏日常做完。**

[![Release](https://img.shields.io/github/v/release/Lvin0507/Gachashift)](https://github.com/Lvin0507/Gachashift/releases/latest)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue)](LICENSE)
![Windows](https://img.shields.io/badge/platform-Windows-0078D6)

[English](README.md) · [中文](README.zh.md) · [下载](https://github.com/Lvin0507/Gachashift/releases/latest)

</div>

Gachashift 本身不玩游戏。每天早上，它按顺序打开你已经在用的自动化工具（MaaEnd、MAA、ok-ww、BAAS、OneDragon、BetterGI），等它们跑完、帮它们收尾，在它们卡住的地方帮一把，最后把一份简短的战报发到你的手机。

<p align="center"><img src="docs/images/home.png" width="720" alt="Gachashift 首页"></p>

## 第一次用？从这里开始

| | |
|---|---|
| 🚀 [**快速上手**](docs/zh/quickstart.md) | 从下载到第一个早上的运行，一步一步来（大约 20 分钟） |
| ⚠️ [**注意事项**](docs/zh/notes.md) | 电脑整晚要怎样、运行时不能做什么、隐私和账号风险 |
| ❓ [**常见问题**](docs/zh/faq.md) | 早上没收到消息、游戏没启动、蔚蓝档案卡弹窗等等 |
| 📖 [**详细说明**](docs/zh/guide.md) | 运作方式、各工具需要的设置、App 各页面、命令行、日志、已知限制 |
| 🛠️ [**开发者说明**](docs/zh/development.md) | 项目结构、开发过程中学到的事、发布新版 |

## 下载

到 [Releases](https://github.com/Lvin0507/Gachashift/releases/latest) 下载 `Gachashift-x.y.z.zip`，解压到一个你有写入权限的文件夹（不要放在 Program Files），然后打开 `Gachashift.exe`，App 会一步步带你完成设置。有新版本时首页会提示；按 **更新** 会自动下载、用 Release 附带的校验码确认文件没被改动、装到原本的文件夹，你的设置和日志都会保留。因为 exe 没有数字签名，Windows 可能会显示“Windows 已保护你的电脑”：按 **更多信息 → 仍要运行** 即可。想从源码运行，请看 [详细说明](docs/zh/guide.md#从源码运行)。

你也需要先装好你玩的每款游戏对应的自动化工具，并确认它们自己能正常运行。

## 支持的游戏

| 游戏 | 工具 | 运行内容 |
|---|---|---|
| 终末地 | [MaaEnd](https://github.com/MaaEnd/MaaEnd) | 启动游戏，执行所有日常任务 |
| 明日方舟（PC 客户端） | [MAA](https://github.com/MaaAssistantArknights/MaaAssistantArknights) | 公招、基建换班、信用商店、领取奖励 |
| 鸣潮（官方或 Steam） | [ok-ww](https://github.com/ok-oldking/ok-wuthering-waves) | 每周乐园，默认每周一 |
| 蔚蓝档案（日服 PC 客户端） | [BAAS](https://github.com/pur1fying/blue_archive_auto_script) | 咖啡厅、课程表、竞技场、扫荡、制造、领取奖励 |
| 绝区零（官方或 Steam） | [OneDragon](https://github.com/OneDragon-Anything/ZenlessZoneZero-OneDragon) | 兑换码、签到、邮件、录像店、咖啡店、领取奖励 |
| 原神 | [BetterGI](https://github.com/babalae/better-genshin-impact) | 邮件、每日委托、委托奖励、探索派遣、秘境（树脂） |
| 其他 | 任何程序或脚本 | 首页的 **＋ 加入其他程序**：Gachashift 启动它，等它关闭、log 出现某一行或到了设定时间，再报告成功或失败 |

每款游戏都可以单独开关，也可以各自设定在星期几运行。全部完成后，Gachashift 会把简短的战报发到 Telegram 或 Discord（默认英文，可改成中文）。需要你手动处理的事放在最前面；全部成功的游戏只占一行，有问题的游戏只列出需要看的任务：

```
🌅 Gachashift 战报 (11-15)

📋 需要你处理
• 原神：每日委托奖励没领到，请去凯瑟琳那里用历练点补领。

『🪐 终末地』✅ 全部完成（16 项）

『🎯 明日方舟』✅ 全部完成（6 项）

『📘 蔚蓝档案』✅ 全部完成（8 项） · 13 分钟

『⚡ 绝区零』✅ 全部完成（8 项） · 6 分钟

『✨ 原神』
每日委托：⚠️部分完成 (3/4)
每日委托奖励：❌失败 (未领取)
✅ 其余 2 项完成
✅ 已运行完毕（用时 12 分钟）
```

“历史”页的运行日志仍然保留每一项任务的完整结果。

## 基于以下项目

Gachashift 只负责调度这些工具并读取它们的日志，所有实际的游戏自动化都是它们的成果：

- [MaaEnd](https://github.com/MaaEnd/MaaEnd)：终末地
- [MaaAssistantArknights](https://github.com/MaaAssistantArknights/MaaAssistantArknights)：明日方舟
- [ok-wuthering-waves](https://github.com/ok-oldking/ok-wuthering-waves)：鸣潮
- [BAAS](https://github.com/pur1fying/blue_archive_auto_script)：蔚蓝档案
- [ZenlessZoneZero-OneDragon](https://github.com/OneDragon-Anything/ZenlessZoneZero-OneDragon)：绝区零
- [BetterGI](https://github.com/babalae/better-genshin-impact)：原神

本仓库不包含也不散布它们的任何代码。每个项目都有自己的授权，使用前请自行确认。

## 免责声明

仅供学习用途。游戏自动化可能违反游戏的用户协议，并可能导致账号被封禁，风险请自行承担。

## 授权

[MIT](LICENSE)
