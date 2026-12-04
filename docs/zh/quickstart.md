# 快速上手

第一次用 Gachashift，照这一页做就好，大约 20 分钟。遇到问题先看 [常见问题](faq.md)，挂机前请看一下 [注意事项](notes.md)。

Gachashift 本身不玩游戏。它在每天早上按顺序打开你已经在用的自动化工具（MaaEnd、MAA、ok-ww、BAAS、OneDragon、三月七小助手、BetterGI），等它们跑完、收好尾，再把战报发到你的手机。所以 **工具自己能跑，Gachashift 才能跑**。

## 1. 先让工具自己跑通

你玩哪几款，就先装好那几款对应的工具，照工具自己的教程设置好，**手动开一次，确认它能从头跑到尾**。

| 游戏 | 工具 | 工具的教程 |
|---|---|---|
| 终末地 | MaaEnd | [MaaEnd](https://github.com/MaaEnd/MaaEnd) |
| 明日方舟（PC 客户端） | MAA | [新手上路](https://docs.maa.plus/zh-cn/manual/newbie.html) |
| 鸣潮 | ok-ww | [ok-ww](https://github.com/ok-oldking/ok-wuthering-waves) |
| 蔚蓝档案（日服 PC） | BAAS | [BAAS](https://github.com/pur1fying/blue_archive_auto_script) |
| 绝区零 | OneDragon | [OneDragon](https://github.com/OneDragon-Anything/ZenlessZoneZero-OneDragon) |
| 崩坏：星穹铁道 | 三月七小助手 | [三月七小助手](https://github.com/moesnow/March7thAssistant) |
| 原神 | BetterGI | [快速上手](https://www.bettergi.com/quickstart.html) |

Gachashift 还需要每个工具的几项设置是对的，例如「完成后退出」「保留自动更新」。不用现在背下来：之后 App 首页会自动检查，不对的地方大多有 **帮我改** 按钮。想先看清单的话在 [详细说明 → 工具需要的设置](guide.md#工具需要的设置)。

## 2. 下载并打开 Gachashift

1. 到 [Releases](https://github.com/Lvin0507/Gachashift/releases/latest) 下载 `Gachashift-x.y.z.zip`。
2. 解压到一个普通文件夹，例如 `D:\Gachashift`。**不要** 放在 `C:\Program Files`，那里没有写入权限。
3. 打开 `Gachashift.exe`。如果出现「Windows 已保护你的电脑」，按 **更多信息 → 仍要运行**（exe 没有数字签名，所以会这样）。

想从源码跑的话，看 [详细说明 → 从源码运行](guide.md#从源码运行)。

## 3. 跟着首页的「开始设置」走

首页最上面有设置向导，一次只显示一步，共五步，每一步要用的东西都直接在卡片里：

1. **打开你玩的游戏**：在卡片里点游戏的名字，然后按 **下一步**。
2. **告诉 Gachashift 每个工具在哪里**：按卡片里的 **自动寻找工具**，它会在你电脑上找工具和游戏本体，填进空着的地方；卡片会显示每款游戏已就绪还是还缺东西。改动会自己保存，没有保存按钮。找不到的，按 **打开它的页面**，在「路径和其他设置」里用「浏览」自己选。
3. **做一次测试运行**：见下面第 4 步。
4. **连接 Telegram 或 Discord（可选）**：按卡片里的 **Telegram** 或 **Discord**，跟着那一页最上面的向导走：贴上 bot token（或 Webhook 网址），剩下的它会自己做，包括发测试消息。每一样去哪里拿，[手机：Telegram 或 Discord](notes.md#手机telegram-或-discord) 有一步一步的说明。不连也可以，战报会留在「历史」页。
5. **设定每天几点运行**：到「排程」页选时间，按 **保存排程**。

<p align="center"><img src="../images/games.zh.png" width="640" alt="找到工具后的游戏页"></p>

五步都做完后向导会收起，首页每天早上给你一个总结：

<p align="center"><img src="../images/home.zh.png" width="640" alt="全部设置好后的首页"></p>

## 4. 第一次测试：一款一款来

到「运行」页，用 **测试单款游戏**，先只跑一款你最有把握的游戏：

- Windows 会问一次要不要给管理员权限，按 **是**（游戏和工具需要）。
- 跑的时候 **不要动鼠标和键盘**，大部分工具都会用你的鼠标。屏幕右边的半透明小窗会显示正在跑什么和最新几行 log。
- 跑完后，战报在输出的最后面。看看每个任务是不是 ✅。

这一款没问题，再测下一款。全部都测过，再用 **立即全部运行** 跑一次完整的，确认游戏之间的衔接也正常。

<p align="center"><img src="../images/run.zh.png" width="640" alt="运行进行中的运行页"></p>

## 5. 睡前检查

- 到「运行」页按 **检查明早的运行**：不开游戏，一次检查所有设置、路径、排程和 Windows 设置，并发一条测试消息到 Telegram / Discord。看到「✅ 都没问题」就可以了。
- 首页如果有提醒（例如电脑会睡眠、会锁屏），照提醒的按钮改掉。原因见 [注意事项](notes.md)。
- 电脑开着、不要登出。屏幕可以关：怎样让屏幕整晚不亮、又不影响运行，见 [睡前](notes.md#睡前)。

## 6. 第一周

- 每天早上看一下战报。需要你手动处理的事会排在最前面。
- 先跑稳一两款，再把其他游戏加进来。
- 「跑之前先自动更新游戏」是实验性功能，先不要开，等日常稳定几天再说。
- 某款游戏没跑好：战报通常会附截图和原因。看不懂的话，到「历史」页按 **打包问题回报**，把桌面上的 zip 传给帮你看的人（Telegram token、Discord webhook、游戏 UID 和 Windows 用户名都会先拿掉）。
