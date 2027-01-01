# mc_launcher_core

Minecraft 模组加载器安装核心模块与命令行工具（安装专用，不包含启动命令拼接）。

支持四种主流模组加载器：

- **Fabric**
- **Quilt**
- **Forge**
- **NeoForge**

核心能力：自动选择加载器版本、BMCLAPI / 上海交大镜像源优先下载、安装器依赖预下载、离线安装自动回退、自定义原版目录映射、版本 JSON 安全应用、Java 路径自动解析，并支持 PyInstaller 打包为独立 EXE。

---

## 目录

- [特性概览](#特性概览)
- [环境要求](#环境要求)
- [快速开始：怎么使用我](#快速开始怎么使用我)
  - [方式一：作为命令行工具（源码运行）](#方式一作为命令行工具源码运行)
  - [方式二：打包成 EXE 独立运行](#方式二打包成-exe-独立运行)
  - [方式三：作为 Python 库集成到启动器项目](#方式三作为-python-库集成到启动器项目)
- [Java 配置说明](#java-配置说明)
- [命令行参数详解](#命令行参数详解)
  - [全局参数](#全局参数)
  - [1. `install`：安装加载器](#1-install安装加载器)
  - [2. `resolve`：仅解析自动版本](#2-resolve仅解析自动版本)
  - [3. `java`：查询实例应使用的 Java](#3-java查询实例应使用的-java)
- [四种加载器具体用法](#四种加载器具体用法)
  - [Fabric](#fabric)
  - [Quilt](#quilt)
  - [Forge](#forge)
  - [NeoForge](#neoforge)
- [自动版本选择规则](#自动版本选择规则)
- [安装流程与安全机制](#安装流程与安全机制)
  - [Fabric / Quilt](#fabric--quilt)
  - [Forge / NeoForge](#forge--neoforge)
  - [NeoForge 26.x 特别规则](#neoforge-26x-特别规则)
  - [自定义原版目录映射](#自定义原版目录映射)
- [打包为 EXE](#打包为-exe)
- [常见问题 FAQ](#常见问题-faq)
- [退出码](#退出码)
- [致谢与许可](#致谢与许可)

---

## 特性概览

- **四加载器统一入口**：`fabric` / `quilt` / `forge` / `neoforge`
- **自动版本选择**：`-v auto` 按各加载器官方规则自动解析推荐/最新稳定版
- **镜像优先下载**：
  - BMCLAPI：Mojang、Forge、Fabric、Quilt、libraries
  - 上海交大 BMCLAPI 镜像：NeoForge Maven
  - 镜像失败自动回退官方源；`--official-first` 可反转顺序
- **Forge / NeoForge 离线安装优化**：
  - 自动解析安装器内部 `install_profile.json` / `version.json`
  - 预下载全部依赖库到 `libraries/`
  - 优先以 `--offline` 运行官方安装器，失败后自动在线重试
- **安全应用产物**：
  - 不删除目标实例目录
  - 只替换 `<id>.json`（必要时替换 `<id>.jar`）
  - 旧文件备份为 `.vanilla-backup`
  - 完整保留 `natives/`、`saves/`、`mods/` 等文件
- **NeoForge 26.x 兼容处理**：
  - 禁止将 `minecraft-client-patched` 写入版本 JSON 的 `libraries`
  - 按完整 Maven `name` 合并/补回原版库，保留不同版本（如 `jspecify:1.0.0` 与 `1.0.1`）
- **自定义原版目录**：支持 `versions/3开a/` 这类非 MC 版本号命名的实例目录
- **Java 路径解析**：按 `javaVersion.majorVersion` 查配置，自动 `javaw.exe -> java.exe`
- **零第三方依赖**：仅使用 Python 标准库

---

## 环境要求

- **Python**：3.8 及以上（源码运行）
- **Java**：安装 Forge / NeoForge 时需要本地可用 Java（版本按目标 MC 决定，例如 MC 26.3 需要 Java 25）
- **网络**：可访问 BMCLAPI / SJTU 镜像或官方源
- **操作系统**：Windows / Linux / macOS（当前默认面向 Windows 路径与 `javaw.exe` 规范化）

---

## 快速开始：怎么使用我

### 方式一：作为命令行工具（源码运行）

1. 将 `mc_launcher_core.py` 放到任意目录，例如 `E:\mc_launcher_core\`。
2. 在同级创建 `config/java_config.json`：

```json
{
  "25": "D:/java/25.0.4/bin/javaw.exe",
  "17": "D:/java/17.0.20/bin/javaw.exe",
  "8":  "D:/java/1.8.0/bin/javaw.exe"
}
```

3. 打开终端，执行安装命令（以 NeoForge 26.3 安装到自定义实例 3开a 为例）：

```bash
cd E:\mwcl
python mc_launcher_core.py install 26.3 neoforge -v auto -d E:\mwcl\.minecraft --vanilla-dir 3开a
```

4. 看到 安装完成，最终版本 id: 3开a 后，E:\mwcl\.minecraft\versions\3开a\3开a.json 即为最终可启动配置。
5. 查询该实例应使用的 Java：

```bash
python mc_launcher_core.py java 3开a -d E:\mwcl\.minecraft
```

---

方式二：打包成 EXE 独立运行

1. 安装 PyInstaller：

```bash
pip install pyinstaller
```

2. 在脚本目录执行打包：

```bash
pyinstaller --onefile --name mc_launcher_core mc_launcher_core.py
```

3. 打包产物位于：

```text
dist\mc_launcher_core.exe
```

4. 将 EXE 与配置放在同一目录：

```text
mc_launcher_core.exe
config\
  java_config.json
```

5. 在终端调用 EXE：

```powershell
mc_launcher_core.exe install 26.3 neoforge -v auto -d E:\mwcl\.minecraft --vanilla-dir 3开a
mc_launcher_core.exe resolve 26.3 neoforge
mc_launcher_core.exe java 3开a -d E:\mwcl\.minecraft
```

提示：若希望作为后台工具被启动器调用且不显示黑框，可使用 --noconsole 打包；但调试阶段建议保留控制台以查看安装器输出。

---

方式三：作为 Python 库集成到启动器项目

将 mc_launcher_core.py 复制到您的启动器工程中，直接 import：

```python
import mc_launcher_core as core

# 1. 自动选版本并安装加载器
version_id = core.install_loader(
    mc_version='26.3',
    loader_version='auto',
    loader_type='neoforge',
    mc_dir=r'E:\mwcl\.minecraft',
    vanilla_dir='3开a',
    config_path=r'E:\mwcl\config\java_config.json',
)
print('安装完成:', version_id)

# 2. 仅查询自动会选中哪个加载器版本
ver = core.resolve_loader_version('26.3', 'neoforge')
print('自动版本:', ver)

# 3. 查询某实例应使用的 Java 路径
java = core.get_java_for_version('3开a', r'E:\mwcl\.minecraft')
print('Java:', java)
```

如果您的项目本身已有下载脚本、只希望复用“加载器安装 + 合并”逻辑，可以直接调用底层函数：

```python
core.install_fabric_like('1.20.1', '0.16.10', 'fabric', mc_dir, vanilla_dir='我的Fabric')
core.install_forge_like('26.3', '26.3.0.119', 'neoforge', mc_dir, vanilla_dir='3开a')
```

---

Java 配置说明

默认查找 config/java_config.json：

```json
{
  "25": "D:/java/25.0.4/bin/javaw.exe",
  "17": "D:/java/17.0.20/bin/javaw.exe",
  "16": "D:/java/17.0.20/bin/javaw.exe",
  "8":  "D:/java/1.8.0/bin/javaw.exe"
}
```

规则：

· 键为 Java 主版本号（整数），值为 Java 可执行文件路径
· 路径指向 javaw.exe 时，运行时自动替换为同目录 java.exe，以便捕获安装器输出
· 精确命中优先；未命中则向上取最接近的更高版本；仍无则取配置中最高版本
· --config 可指定自定义配置文件路径
· --java 可直接覆盖安装器使用的 Java，跳过配置查找

配置查找优先级（兼容 EXE 与源码运行）：

1. --config 指定路径
2. EXE 同级目录 config/java_config.json
3. EXE 同级目录 java_config.json
4. 当前工作目录 config/java_config.json
5. .minecraft/config/java_config.json 及其上级目录
6. 模块目录或 PyInstaller _MEIPASS/config/java_config.json

---

命令行参数详解

全局参数

```bash
mc_launcher_core [-q] <子命令> ...
```

参数 说明
-q, --quiet 减少日志输出

---

1. install：安装加载器

```bash
mc_launcher_core install <mc_version> <loader> [选项]
```

位置参数：

参数 说明
mc_version Minecraft 版本，如 26.3、1.20.1
loader fabric / quilt / forge / neoforge

选项：

选项 默认值 说明
-v, --loader-version auto 加载器版本；auto 表示自动选择
-d, --dir .minecraft .minecraft 根目录
--vanilla-dir 等于 mc_version 目标实例在 versions/ 下的目录名
--config 自动查找 java_config.json 路径
--java 自动解析 安装器使用的 Java 路径，覆盖配置
--official-first 关闭 优先官方源，失败再回退镜像

---

2. resolve：仅解析自动版本

不执行安装，只输出自动选择结果：

```bash
python mc_launcher_core.py resolve <mc_version> <loader>
```

示例：

```bash
python mc_launcher_core.py resolve 26.3 neoforge
python mc_launcher_core.py resolve 1.20.1 forge
python mc_launcher_core.py resolve 1.20.1 fabric
python mc_launcher_core.py resolve 26.3 quilt
```

---

3. java：查询实例应使用的 Java

```bash
python mc_launcher_core.py java <version_id> -d <mc_dir> [--config <path>]
```

示例：

```bash
python mc_launcher_core.py java 3开a -d E:\mwcl\.minecraft
```

行为：

1. 读取 versions/<version_id>/<version_id>.json
2. 沿 inheritsFrom 链查找 javaVersion.majorVersion
3. 按 major 查 java_config.json
4. 链上无 javaVersion 时按 MC 版本兜底映射

---

四种加载器具体用法

Fabric

```bash
# 自动选择最新 stable loader
python mc_launcher_core.py install 1.20.1 fabric -v auto -d E:\mwcl\.minecraft

# 指定 loader 版本
python mc_launcher_core.py install 1.20.1 fabric -v 0.16.10 -d E:\mwcl\.minecraft

# 安装到自定义实例名
python mc_launcher_core.py install 1.20.1 fabric -v auto -d E:\mwcl\.minecraft --vanilla-dir 我的Fabric
```

Quilt

```bash
# 自动选择（MC 26.x 会自动避开旧版 ASM 不兼容问题）
python mc_launcher_core.py install 26.3 quilt -v auto -d E:\mwcl\.minecraft --vanilla-dir 3开a

# 手动指定
python mc_launcher_core.py install 26.3 quilt -v 0.31.0-beta.4 -d E:\mwcl\.minecraft --vanilla-dir 3开a
```

Forge

```bash
# 自动选择 recommended，无则 latest
python mc_launcher_core.py install 1.20.1 forge -v auto -d E:\mwcl\.minecraft

# 手动指定 Forge 版本
python mc_launcher_core.py install 1.20.1 forge -v 47.3.0 -d E:\mwcl\.minecraft
```

NeoForge

```bash
# 现代版（>= 1.20.2）：自动选择匹配 MC 的最新稳定版
python mc_launcher_core.py install 26.3 neoforge -v auto -d E:\mwcl\.minecraft --vanilla-dir 3开a

# 现代版手动指定
python mc_launcher_core.py install 26.3 neoforge -v 26.3.0.119 -d E:\mwcl\.minecraft --vanilla-dir 3开a

# 旧版（<= 1.20.1）：使用 legacy 坐标与版本格式
python mc_launcher_core.py install 1.20.1 neoforge -v auto -d E:\mwcl\.minecraft
```

---

自动版本选择规则

加载器 自动规则
Fabric 从 Meta 列表优先取第一个 stable=true 的 loader，否则取最新
Quilt 优先取兼容版本；MC 26.x 排除已知 ASM 过旧的旧版（如 0.24.0），优先 0.31.x+；无则取稳定版，再回退最新预发布版
Forge 读取 promotions_slim.json，优先 <mc>-recommended，否则 <mc>-latest
NeoForge（<=1.20.1） 从 net.neoforged:forge 元数据筛选 1.20.1-47.1.x 格式，取最新 loader 版本
NeoForge（>=1.20.2） 从 net.neoforged:neoforge 元数据筛选 {mc_version}.*，优先稳定版，取最新

---

安装流程与安全机制

Fabric / Quilt

1. 从 Meta API 下载轻量 profile JSON
2. 下载 profile 中声明的 libraries
3. 与原版 JSON 扁平合并：
   · 按完整 Maven name 合并 libraries
   · 拼接 arguments.jvm 与 arguments.game
   · 补全原版字段（assetIndex、downloads、javaVersion 等）
4. 删除 inheritsFrom
5. 写入 versions/<vanilla_dir>/<vanilla_dir>.json
6. 旧 JSON 备份为 .vanilla-backup
7. 保留原版 jar

Forge / NeoForge

1. 下载官方 installer 到 .minecraft/installers/
2. 解析 installer 内部 install_profile.json / version.json，预下载依赖到 libraries/
3. 缺失时自动创建 stub launcher_profiles.json
4. 以 --installClient 运行安装器，优先 --offline
5. 离线失败自动在线重试
6. 读取安装器生成的版本 JSON
7. 按完整 Maven name 补回原版缺失的库（不改 arguments）
8. 过滤任何 minecraft-client-patched 条目（防止旧数据污染）
9. 若安装器生成版本目录 jar，则替换目标 jar；否则保留原版 jar
10. 删除安装器生成的临时版本目录
11. 旧目标 JSON / JAR 备份为 .vanilla-backup

NeoForge 26.x 特别规则

· minecraft-client-patched-<ver>.jar 位于：
  libraries/net/neoforged/minecraft-client-patched/<ver>/
· neoforge-<ver>-universal.jar 位于：
  libraries/net/neoforged/neoforge/<ver>/
· 这两个 jar 绝不能写入版本 JSON 的 libraries
· 它们由 FML 在 PROD 模式下通过 -DlibraryDirectory 自动加载
· 若写入版本 JSON 的 libraries，启动器会把 patched jar 放入 -cp，触发 FML 误判为 DEV 模式并报错 The patched Minecraft jar is missing

自定义原版目录映射

当原版目录名与 MC 版本号不一致时：

```bash
python mc_launcher_core.py install 26.3 neoforge -v auto -d E:\mwcl\.minecraft --vanilla-dir 3开a
```

行为：

· 安装期间临时创建 versions/26.3/ 并映射到 3开a（JSON 复制、JAR 硬链接或复制）
· 安装完成后自动清理临时标准目录
· 最终产物仍写入 versions/3开a/

---

打包为 EXE

基础打包

```bash
pip install pyinstaller
pyinstaller --onefile --name mc_launcher_core mc_launcher_core.py
```

产物：

```text
dist\
  mc_launcher_core.exe
```

推荐部署结构

```text
mc_launcher_core.exe
config\
  java_config.json
.minecraft\
  versions\
  libraries\
  assets\
```

无控制台打包（后台调用）

```bash
pyinstaller --onefile --noconsole --name mc_launcher_core mc_launcher_core.py
```

注意：隐藏控制台后安装器的 stdout 不可见，排查问题时不推荐。

---

常见问题 FAQ

1. Quilt 启动报 Unsupported class file major version 69

原因：旧版 Quilt Loader 内置 ASM 不支持 Java 25 字节码（class file major version 69）。

处理：

· 使用 -v auto，当前自动逻辑会排除 0.24.0 等旧版
· 或手动指定兼容版本：-v 0.31.0-beta.4

2. NeoForge 报 The patched Minecraft jar is missing

检查：

· 版本 JSON 的 libraries 中是否被错误写入 minecraft-client-patched
· libraries/net/neoforged/minecraft-client-patched/<ver>/minecraft-client-patched-<ver>.jar 是否存在
· libraries/net/neoforged/neoforge/<ver>/neoforge-<ver>-universal.jar 是否存在

本工具会自动过滤错误条目并补回缺失的原版库。

3. NeoForge 安装器连接 maven.neoforged.net 超时

原因：官方 Maven 在国内网络下可能不可达。

处理：

· 工具默认使用 SJTU 镜像下载安装器与预下载依赖
· 离线模式失败会自动回退在线模式
· 检查 .minecraft/libraries/ 中对应依赖是否已预下载成功

4. 安装后原版文件是否会被删除？

不会。工具只替换目标实例目录中的 <target_id>.json（必要时替换 <target_id>.jar），并备份为 .vanilla-backup；natives/、saves/、mods/ 等均保留。

5. 版本库缺少 org.jspecify:jspecify:1.0.0

原因：早期按 group:artifact 去重可能误覆盖原版版本。

处理：当前实现按完整 Maven name 合并，并自动补回原版缺失的库（NeoForge 的 1.0.1 与原版 1.0.0 可共存）。

6. 原版目录不完整报错

确保 versions/<vanilla_dir>/ 下同时存在：

· <vanilla_dir>.json
· <vanilla_dir>.jar

---

退出码

退出码 说明
0 成功
1 参数错误、网络失败、安装失败、配置缺失等

---

致谢与许可

本工具的镜像策略与安装器处理思路参考并整合了以下开源社区实践：

· DeepSeek
· 社区 NeoForge / Quilt 安装经验

具体许可证请遵循您所在项目的整体协议要求。