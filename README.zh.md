<div align="center">

<img src="assets/gachashift.png" alt="Gachashift" width="160">

# Gachashift

**你睡觉的时候，帮你把游戏日常做完。**

[![Release](https://img.shields.io/github/v/release/Lvin0507/Gachashift)](https://github.com/Lvin0507/Gachashift/releases/latest)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue)](LICENSE)
![Windows](https://img.shields.io/badge/platform-Windows-0078D6)

[English](README.md) · [中文](README.zh.md) · [下载](https://github.com/Lvin0507/Gachashift/releases/latest)

</div>

Gachashift 本身不玩游戏。每天早上，它按顺序打开你已经在用的自动化工具（MaaEnd、MAA、ok-ww、BAAS、OneDragon、三月七小助手、BetterGI，或你自己加入的任何程序），等它们跑完、帮它们收尾，在它们卡住的地方帮一把，最后把一份简短的战报发到你的手机。

<p align="center"><img src="docs/images/home.zh.png" width="720" alt="Gachashift 首页"></p>

## 第一次用？从这里开始

| | |
|---|---|
| 🚀 [**快速上手**](docs/zh/quickstart.md) | 从下载到第一个早上的运行，一步一步来（大约 20 分钟） |
| ⚠️ [**注意事项**](docs/zh/notes.md) | 电脑整晚要怎样、运行时不能做什么、隐私和账号风险 |
| ❓ [**常见问题**](docs/zh/faq.md) | 早上没收到消息、游戏没启动、蔚蓝档案卡弹窗等等 |
| 📖 [**详细说明**](docs/zh/guide.md) | 运作方式、各工具需要的设置、App 各页面、命令行、日志、已知限制 |
| 🛠️ [**开发者说明**](docs/zh/development.md) | 项目结构、开发过程中学到的事、发布新版 |

### 只玩原神或绝区零？

大部分人从这两款开始。先照下面把工具设好、手动跑通一次，再打开 Gachashift，会省掉很多来回：

| | 原神（[BetterGI](https://www.bettergi.com/quickstart.html)） | 绝区零（[OneDragon](https://github.com/OneDragon-Anything/ZenlessZoneZero-OneDragon)） |
|---|---|---|
| 在工具里 | 设好游戏路径；在一条龙配置里开你要的任务，开了自动秘境就要选好秘境；这个配置的完成后操作选 **关闭游戏和软件**（不要选关机）；脚本设置里打开「自动更新已订阅脚本」和「命令行启动前先更新」 | 设好游戏路径和账号实例；在一条龙清单里开你要的应用；保留代码自动更新；体力计划打开 **每日重置** |
| 在 Gachashift 的游戏页 | 选早上要跑的一条龙配置，选服务器 | 选游戏客户端（官方启动器或 Steam），选服务器 |
| 要知道 | BetterGI 只在原神是最前面的窗口时才会动，所以运行时不要用电脑。想让每日委托更常做满：在游戏里把委托地区选成 **挪德卡莱**（那里全是打怪委托；蒙德的滑翔挑战这类脚本不支持），队伍要能稳定打赢，委托地点附近的传送锚点要先解锁。这三点是照委托脚本的说明写的，还没有在我自己的账号上验证过 | Steam 版要让 Steam 能自动登录；每次游戏更新后，手动打开一次 OneDragon |

然后在 Gachashift 里：按 **自动寻找工具** → 到「运行」页用 **测试单款游戏** 跑一次 → 到「排程」页设时间 → 睡前按 **检查明早的运行**。设置不对的地方，首页会提醒，大多有 **帮我改** 按钮。排程运行跑完后默认会关机，不想关机就在「设置 → 运行时」关掉「完成后关机」。每一步的细节在 [快速上手](docs/zh/quickstart.md)。

## 下载

到 [Releases](https://github.com/Lvin0507/Gachashift/releases/latest) 下载 `Gachashift-x.y.z.zip`，解压到一个你有写入权限的文件夹（不要放在 Program Files），然后打开 `Gachashift.exe`，首页的向导会一次一步带你完成设置，连接 Telegram 或 Discord 只要贴上一个 token 或网址。有新版本时首页会提示；按 **更新** 会自动下载、用 Release 附带的校验码确认文件没被改动、装到原本的文件夹，你的设置和日志都会保留。每一版改了什么，写在 [Releases](https://github.com/Lvin0507/Gachashift/releases) 页。因为 exe 没有数字签名，Windows 可能会显示“Windows 已保护你的电脑”：按 **更多信息 → 仍要运行** 即可。想从源码运行，请看 [详细说明](docs/zh/guide.md#从源码运行)。

你也需要先装好你玩的每款游戏对应的自动化工具，并确认它们自己能正常运行。

## 支持的游戏

| 游戏 | 工具 | 运行内容 |
|---|---|---|
| 终末地 | [MaaEnd](https://github.com/MaaEnd/MaaEnd) | 启动游戏，执行所有日常任务 |
| 明日方舟（PC 客户端） | [MAA](https://github.com/MaaAssistantArknights/MaaAssistantArknights) | 公招、基建换班、信用商店、领取奖励 |
| 鸣潮（官方或 Steam） | [ok-ww](https://github.com/ok-oldking/ok-wuthering-waves) | 每日任务（体力、每日奖励、邮件、先约电台、每周乐园），或只跑每周乐园 |
| 蔚蓝档案（日服 PC 客户端） | [BAAS](https://github.com/pur1fying/blue_archive_auto_script) | 咖啡厅、课程表、竞技场、扫荡、制造、领取奖励 |
| 绝区零（官方或 Steam） | [OneDragon](https://github.com/OneDragon-Anything/ZenlessZoneZero-OneDragon) | 兑换码、签到、邮件、录像店、咖啡店、领取奖励 |
| 崩坏：星穹铁道 | [三月七小助手](https://github.com/moesnow/March7thAssistant) | 你在它里面设好的完整运行：清体力、差分宇宙、混沌回忆等、每日实训、领奖 |
| 原神 | [BetterGI](https://github.com/babalae/better-genshin-impact) | 邮件、每日委托、委托奖励、探索派遣、秘境（树脂） |
| 其他 | 任何程序或脚本 | 首页的 **＋ 加入其他程序**：Gachashift 启动它，等它关闭、log 出现某一行或到了设定时间，再报告成功或失败 |

每款游戏都可以单独开关，也可以各自设定在星期几运行；它的页面会列出工具早上要跑的任务，每项都有开关。跑过之后，同一页还会显示这款游戏最近一次的结果：哪一项失败、要你做什么，以及最近七天每天一个圆点，点一下就看那一天。

<p align="center"><img src="docs/images/games.zh.png" width="720" alt="游戏页：开关、星期几、工具的任务和最近一次的结果"></p>

全部完成后，Gachashift 会把简短的战报发到 Telegram 或 Discord（默认英文，可改成中文）。需要你手动处理的事放在最前面；全部成功的游戏只占一行，有问题的游戏只列出需要看的任务：

```
🌅 Gachashift 战报 (12-02)

⏱️ 5 款游戏 · 共 54 分钟 · 06:04 跑完

📋 需要你处理
• 原神：每日委托奖励没领到。请手动把没做完的委托做完（战报里有写是哪个），再去凯瑟琳那里领。

『🪐 终末地』✅ 全部完成（16 项） · 14 分钟

『🎯 明日方舟』✅ 全部完成（6 项） · 9 分钟

『📘 蔚蓝档案』✅ 全部完成（8 项） · 13 分钟

『⚡ 绝区零』✅ 全部完成（8 项） · 6 分钟

『✨ 原神』
每日委托：⚠️部分完成 (3/4)
每日委托奖励：❌失败 (未领取)
✅ 其余 3 项完成
⏱️ 用时 12 分钟
```

“历史”页的运行日志仍然保留每一项任务的完整结果。

### 运行的时候

设好了准备睡觉？[睡前](docs/zh/notes.md#睡前) 有几个让屏幕整晚不亮的设置。

<p align="center"><img src="docs/images/run.zh.png" width="720" alt="运行进行中的运行页"></p>

- **看着它跑**：“运行”页把各游戏排成时间线，并列出正在跑的那款游戏的每个任务，工具做到哪里就显示到哪里。

- **还有人在用电脑？** 排程时间到时，Gachashift 会看键盘鼠标、全屏程序和声音。有人在用的话，角落会跳出小窗问你：现在开始、晚点再跑，或今天跳过；全屏打游戏时绝不打扰，只会先等。不管哪种都会通知你的手机，而且有最晚开始时间。这些都能在「设置 → 有人在用电脑」里调整。
- **随时停下**：按住 **Ctrl+Alt+Shift+S** 约一秒，或用托盘图标、App 里的停止按钮。游戏会被关掉，战报会列出停止前完成的部分。
- **在手机上看进度**：Telegram / Discord 会有一条静音消息，每款游戏开始和跑完时更新；只有最后的战报会响通知。
- **用 Telegram 或 Discord 远程操作**（可选，「设置 → Telegram / Discord → 用 Telegram 远程操作 / 用 Discord 远程操作」）。只回应你自己的对话或频道；Telegram 在对话框打 `/` 会出现清单，Discord 用 `!` 开头（`!status`）：

  | 指令 | 作用 |
  |---|---|
  | `/status` | 正在跑什么、下次几点跑、上次结果 |
  | `/shot` | 电脑现在的画面截图 |
  | `/stop` | 停止运行（或停止等电脑空出来），之后会收到战报 |
  | `/skip` | 跳过今天的运行；已经在跑就停下来 |
  | `/skip zzz` | 正在跑的这次（或下一次）运行只跳过这款游戏，例如它在维护 |
  | `/later 07:30` | 今天的运行改成指定时间才开始 |
  | `/run` | 马上开始完整运行，不问电脑前的人 |
  | `/cancel` | 取消 `/skip` 或 `/later` |
  | `/update` | 只限从源码运行：从 GitHub 拿最新的代码，并用新代码重新启动（只接受你本人的私聊） |
  | `/rollback` | 退回上一次 `/update` 之前的代码 |
  | `/help` | 列出这些指令 |
- **已知问题通知**：某个工具出了只有作者才能修的问题时（例如把领到的奖励报成没领到），App 会弹一次小窗口，战报也会说明那个 ⚠️ 不用你处理；修好后自己消失。
- **预下载和维护通知**（原神、星铁、绝区零）：早上运行前，HoYoPlay 开放预下载或公告维护时，手机会收到一条消息，当天可以用 `/skip` 跳过那款游戏。
- **半透明的进度小窗**显示正在跑的游戏、任务做完几项和正在做哪一项、用时和最新几行 log。鼠标会穿过它，截图也截不到它，不会干扰工具。
- **战报跟着你的工具走**：你在工具里开的任务都会列出来（原神会列出 BetterGI 一条龙配置里的每一步，连配置组里的每个脚本都有），第一次出现那天会标「(新任务)」。每款游戏和整次运行的用时都会写出来，失败的任务会附截图。
- **常见的小问题自己处理**：什么都没完成的游戏会在其他游戏之后再试一次，终末地只补做没完成的任务，BAAS 不认识的蔚蓝档案弹窗会被点掉，鸣潮进游戏后还要下载时会等它下载完再跑。
- **游戏要更新的那几天**：原神（国际服）的版本太旧进不了游戏时，会在两分钟后结束，战报写明要更新到哪一版，不会白等一小时。打开「设置 → 运行时 → 跑之前先自动更新游戏」（默认关闭，实验性）后，Gachashift 会先更新再跑：Steam 上的鸣潮、绝区零和终末地交给 Steam 下载，蔚蓝档案在它的启动器里更新，原神和星铁（国际服）在 HoYoPlay 里更新。HoYoPlay 这一部分是最新加入的，还没有在无人看管时完整更新成功过，头几次请留意战报。完整运行前，留着没关又闲置的 HoYoPlay 会被关掉。更新后游戏要你同意新条款时（星铁、蔚蓝档案），Gachashift 不会替你同意，只会提前结束并写进「需要你处理」。明日方舟（PC 版）在 GRYPHLINK（鹰角启动器）里更新：Gachashift 会把启动器开到明日方舟那一页，从启动器自己的日志读出按钮是「开始游戏」还是「更新游戏」，是更新就按下去。这一部分是新加的，还没有真的更新成功过。GRYPHLINK 弹出的其他窗口（启动器自己的更新、协议）都留给你，并写进「需要你处理」。官方启动器版的鸣潮和绝区零仍要自己更新。

## 基于以下项目

Gachashift 只负责调度这些工具并读取它们的日志，所有实际的游戏自动化都是它们的成果：

- [MaaEnd](https://github.com/MaaEnd/MaaEnd)：终末地
- [MaaAssistantArknights](https://github.com/MaaAssistantArknights/MaaAssistantArknights)：明日方舟
- [ok-wuthering-waves](https://github.com/ok-oldking/ok-wuthering-waves)：鸣潮
- [BAAS](https://github.com/pur1fying/blue_archive_auto_script)：蔚蓝档案
- [ZenlessZoneZero-OneDragon](https://github.com/OneDragon-Anything/ZenlessZoneZero-OneDragon)：绝区零
- [March7thAssistant](https://github.com/moesnow/March7thAssistant)：崩坏：星穹铁道
- [BetterGI](https://github.com/babalae/better-genshin-impact)：原神

本仓库不包含也不散布它们的任何代码。每个项目都有自己的授权，使用前请自行确认。

## 免责声明

仅供学习用途。游戏自动化可能违反游戏的用户协议，并可能导致账号被封禁，风险请自行承担。

## 授权

[MIT](LICENSE)
