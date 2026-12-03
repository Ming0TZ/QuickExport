# 参与开发

欢迎提 issue 和 pull request。改代码之前，先看一遍这份说明。

## 文件结构

```
quick_export.pyp          插件入口：注册七个命令，负责弹提示框
quickexport/
  naming.py               文件名规则、改名规则、− + 的数字规则、提示文字
  settings.py             导出文件夹的默认值、检查、保存和读取
  editing.py              输入框的编辑规则：打字、删除、移动光标、选字、复制粘贴
  exporter.py             导出：四种格式和“归档”
  dialog.py               全部界面：设置窗口和快速导出面板
  desktop.py              向 Windows 要的两样东西：鼠标位置、拖动窗口
res/icons/                命令图标（64×64，C4D 按 32×32 显示）
tests/                    测试
tools/make_icons.py       重新生成图标
tools/make_release.py     生成给别人下载的安装包
docs/images/              README 里的截图
docs/使用说明.txt         放进安装包的使用说明，用记事本就能看
```

三条界线，改代码时请保持：

- `naming.py`、`settings.py`、`editing.py` 是纯 Python，不 `import c4d`。规则都写在这里，不开 C4D 就能测
- `dialog.py` 里的面板不直接执行命令、不直接弹窗，这些都是创建面板时传进去的函数。测试时换成替身，就不会真的导出或弹窗
- `quick_export.pyp` 只做注册和弹提示框，不放规则

## 测试

先写一个会失败的测试，再写让它通过的代码。

### 不用 C4D 的测试

在项目根目录运行：

```
python -m unittest discover -s tests -t .
```

### 要在 C4D 里跑的检查

`tests/c4d_checks.py` 检查导出、设置窗口、面板和命令注册，要在 C4D 里面运行：在 C4D 的脚本管理器里打开这个文件并执行，结果显示在控制台里，最后一行是 `OK` 就是全部通过。

- 这样检查的是已经装进 C4D 的那一份插件，所以改代码请直接改 plugins 文件夹里的那一份
- 它用临时的场景、文件夹和设置文件，不碰你打开的场景和保存的设置
- 运行时会有小窗口一闪而过，那是它在打开、关闭设置窗口和面板
- `RegisteredCommandsTest` 要求插件已经装好，并且装好后重启过 C4D
- 当前场景如果是空的“未标题”，C4D 会在检查打开临时场景时关掉它，再新开一个空场景。这是 C4D 本来的行为

面板的检查模拟的是 C4D 发来的消息，不等于真鼠标、真键盘。改了鼠标或键盘相关的代码，请再用手试一遍：鼠标移到按钮上再移开、按住空白处拖动窗口、在框里打字和选字、用中文输入法打字。

### 检查代码

```
python -m pyflakes quickexport tests tools quick_export.pyp
```

- 语法要让 Python 3.9 能用（C4D 2023.0 自带 3.9，2023.2 是 3.10，2024 起是 3.11）
- 每行不超过 120 个字符
- 只用 C4D 2023 就有的接口。新版本才有的常量用 `getattr(c4d, "名字", 备用值)` 取

## 面板是怎么搭的

面板上除了窗口本身，全部是插件自己画的（`GeUserArea`）。

- `_Area`：面板上的一块，和面板一样宽，四周的留白也算在这一块里。留白以外的部分叫“热区”，就是按钮或输入框本身。按热区是点击；按留白是拖动窗口
- `Button`：三种样子。导出按钮（`TILE`）、− 和 +（`STEP`）、只有字的“设置”（`LINK`）
- `Label`：标题和小标题。`Blank`：停靠时把“设置”顶到最下面的空白
- `TextBox`：自己画的输入框，编辑规则在 `editing.LineEdit` 里
- `Panel`：把上面这些排起来。按钮被点、输入框里打了字，都像 C4D 自己的控件那样告诉面板：面板的 `Command` 收到这一块的 ID

## C4D 界面上踩过的坑

这些都是实测出来的，代码里的写法大多是因为它们。

- **命令面板和菜单里只能放命令**，放不进输入框，所以插件有自己的面板
- **`PLUGINFLAG_HIDEPLUGINMENU`**：带这个标记的命令不在扩展菜单里显示，但照样能用，Shift+C 也搜得到。一个插件只剩一个可见命令时，它直接出现在扩展菜单里，不套子菜单
- **C4D 自带的按钮拉高以后会变成圆胶囊**，所以按钮自己画
- **C4D 2023 没有画圆角矩形的函数**，所以圆角是逐个像素混色画出来的
- **C4D 2023、2024 用大号字（`FONT_BIG`）什么也画不出来**：这两版的首选项里，“大字体”那一项被注释掉了（`prefsinterface.res`），大号字没有配好。所以导出按钮只在 2026 起用 `FONT_BIG`，更早的版本用 `FONT_BOLD`（`dialog.TILE_FONT`）。2025 没测过，为了保险也用粗体
- **C4D 自带的输入框不能让字居中，也不能改字号**，所以输入框自己画
- **键盘事件**：字母键的 `BFM_INPUT_CHANNEL` 是大写字母的编码，`BFM_INPUT_ASC` 是打出的字；输入法上屏的字，编码是 229。`InputEvent` 返回 `True`，这个键就不会再触发 C4D 的快捷键
- **鼠标移到一块上**：C4D 会发 `BFM_GETCURSORINFO`，里面的 `BFM_DRAG_SCREENX`、`BFM_DRAG_SCREENY` 是屏幕坐标
- **鼠标离开时 C4D 不通知**，`GetInputState` 给的位置又可能是旧的。所以按钮亮着的时候，用定时器去问 Windows 鼠标在哪（`desktop.py`）
- **在 C4D 里不要向别的线程的窗口要东西**。`GetWindowText`、`SendMessage` 这类函数，对同一个进程里别的线程的窗口，会一直等对方回应。对方正在忙（比如 Redshift 在渲染）时永远等不到，C4D 的主线程就卡死了，只能强行结束。开发时一个调试脚本在 C4D 里枚举所有窗口、逐个取标题，就这样卡死过一次。`desktop.py` 只取鼠标正下方那个窗口的标题，那是面板自己所在的窗口，在主线程上；改这段代码或者写调试脚本时，请保持这一点
- **Windows 规定带系统标题栏的窗口最窄 136 像素**。`DLG_TYPE_ASYNC_TOOLBAR` 这种窗口用的是 C4D 自己的小标题栏，可以更窄。`Open()` 里的宽度包含左右各 8 像素看不见的边框
- **64×64 的图标要标成 2 倍**（`BASEBITMAP_DATA_GUIPIXELRATIO` = 2.0），不然会按 64×64 显示，大一倍
- **导出格式的编号**在 2023、2024、2026 里相同，但常量的名字各版本不一样，所以 `exporter.py` 里直接写编号
- **`SaveProject` 显示的进度条存完不会自己收起**（`SAVEPROJECT_PROGRESSALLOWED`）：条纹进度条会一直转，看起来像还没存完，所以存完要调用 `c4d.StatusClear()`。C4D 2025 起推荐写 `c4d.gui.StatusClear()`，但 2023、2024 只有旧写法，Maxon 也说明旧写法会一直保留，所以插件里的状态栏调用都用旧写法
- **`SaveProject` 建不了工程文件夹时会弹 C4D 自己的提示框，并一直等人点“确定”**，不带 `SAVEPROJECT_DIALOGSALLOWED` 也一样。所以先建好上一层文件夹（`os.makedirs`）。在 C4D 里跑实验脚本时尤其要注意：提示框会把 C4D 卡住
- **工程里 .c4d 的名字**：带 `SAVEPROJECT_USEDOCUMENTNAMEASFILENAME` 时跟场景名，不带时跟工程文件夹名（只用没保存过的场景试过），两种都会把最后一个点后面的部分当扩展名切掉（`椅子1.5` 变成 `椅子1.c4d`）。插件带着这个标记存，存完再把 .c4d 改成文件夹的名字
- **`SetDocumentName` 会把场景标成“有改动”，而且没有办法再清掉**。所以已保存的场景一律不改名
- **已保存场景的名字就是它的文件名**。给它改名后按 Ctrl+S，会存成新名字的文件，原文件不变

## 图标

图标由 `tools/make_icons.py` 画出来：

```
python tools/make_icons.py "RobotoCondensed[wght].ttf 的路径"
```

需要 Pillow 和 Google 的 Roboto Condensed 可变字体（SIL Open Font License）。仓库里只放画好的图片，不放字体文件。要加新格式的图标，在脚本的 `LABELS` 里加上它的字母。

## 发布清单

1. **换成正式的插件 ID**。`quick_export.pyp` 里现在是 Maxon 留给测试用的公用 ID，两个插件用了同一个 ID，后加载的那个就注册不上。在 https://plugincafe.maxon.net/c4dpluginid_cp 免费申请 7 个，替换 `EXPORT_COMMANDS`、`PROJECT_COMMAND`、`PANEL_COMMAND` 和 `SETTINGS_COMMAND`，再把 `tests/c4d_checks.py` 里对应的编号一起改掉
2. 跑一遍上面的两种测试
3. 在 `CHANGELOG.md` 里写上版本号和日期
4. 运行 `python tools/make_release.py 版本号`，生成 `dist/QuickExport-版本号.zip`。里面是 `使用说明.txt`（来自 `docs/使用说明.txt`）和一个只装插件文件的 `QuickExport` 文件夹，不带测试和开发工具。`docs/使用说明.txt` 里的说明要和 README 保持一致
5. 在 GitHub 上新建 Release，标签写 `v版本号`，上传这个 zip
