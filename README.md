# RoboTwin2.0 标注可视化工具

`episode_visualizer` 是一个面向 RoboTwin2.0 标注结果的静态网页可视化工具。

它会读取各个任务目录下的 `aloha-agilex_clean_50/complete_annotation_data/episode*.json`，并在网页中展示：

- 任务名称和 episode 序号
- 逐帧进度条
- 当前帧图像
- `total_subtasks`
- 当前帧的 `current_subtask`
- 当前帧的 `moving_instruction`
- 当前 subtask 对应的目标图像

## 目录说明

- `generate_manifest.py`
  扫描数据目录，生成页面使用的 `manifest.json`
- `index.html`
  页面入口
- `styles.css`
  页面样式
- `app.js`
  前端交互逻辑
- `manifest.json`
  由脚本生成，不建议手动修改

## 1. 获取代码

先克隆 `episode_visualizer` 仓库。

推荐目录结构：

```text
工作目录/
├── RoboTwin2.0/
└── episode_visualizer/
```

也就是：

- 数据集和任务目录放在 `RoboTwin2.0/`
- 可视化工具单独放在同级的 `episode_visualizer/`

后面的命令默认都在 `episode_visualizer/` 目录内执行。

## 2. 下载数据

数据集链接：

`https://huggingface.co/datasets/qshou-coder/Robotwin_Recaptioned`

数据集下载后，目录结构应类似：

```text
工作目录/
├── episode_visualizer/
└── RoboTwin2.0/
    ├── click_bell/
    │   └── aloha-agilex_clean_50/
    ├── adjust_bottle/
    │   └── aloha-agilex_clean_50/
    ├── put_bottles_dustbin/
    │   └── aloha-agilex_clean_50/
    └── ...
```

也就是说：

- 你进入的是 `episode_visualizer/`
- 数据任务目录在 `../RoboTwin2.0/`

如果你使用 Hugging Face CLI，可以参考：

```bash
pip install -U "huggingface_hub[cli]"
huggingface-cli download qshou-coder/Robotwin_Recaptioned --repo-type dataset --local-dir ../RoboTwin2.0
```

上面这个 `--local-dir ../RoboTwin2.0` 的意思是：把数据下载到 `episode_visualizer` 同级的 `RoboTwin2.0/` 目录。

如果你使用 `git lfs` 或其他下载方式，也请保证最终目录关系满足上面的结构。

## 3. 安装环境

这个可视化工具依赖：

- Python 3.9 及以上
- 一个本地 HTTP 服务
- `h5py`
- `Pillow`

安装方式：

```bash
pip install h5py Pillow
```

如果你希望单独创建环境，可以这样做：

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install h5py Pillow
```

## 4. 生成页面索引

在 `episode_visualizer/` 目录内运行：

```bash
python3 generate_manifest.py
```

默认会读取：

```text
../RoboTwin2.0/
```

运行后会生成：

```text
episode_visualizer/manifest.json
episode_visualizer/task_manifests/
```

其中：

- `manifest.json` 只保存任务列表、episode 列表和每个任务对应的懒加载路径
- `task_manifests/<task>.json` 保存该任务下的详细逐帧信息

页面会先加载一个很小的 `manifest.json`，等你选择任务后再加载对应的 `task_manifests/<task>.json`。

如果数据有更新，重新执行一次这个命令即可。

说明：

- 第一次运行可能较慢，因为脚本会从 `data/episode*.hdf5` 中补导出缺失的相机帧
- 后续再次运行会快很多，因为脚本会复用 `.cache/frame_exports/` 里的导出状态缓存
- 默认会生成紧凑版 `manifest.json`，写文件也会更快

如果你只想先生成单个任务或单个 episode，也可以这样：

```bash
python3 generate_manifest.py --task adjust_bottle
python3 generate_manifest.py --task adjust_bottle --episode episode0
```

如果你想看格式化后的 `manifest.json`，可以手动加：

```bash
python3 generate_manifest.py --pretty
```

如果导出逻辑版本发生变化，脚本会自动重新导出对应图片，不需要额外参数。

如果你的数据目录不叫 `RoboTwin2.0`，也可以手动指定：

```bash
python3 generate_manifest.py --data-root ../你的数据目录
```

## 5. 启动本地网页

由于页面还需要访问同级的 `RoboTwin2.0/` 数据目录，所以 HTTP 服务需要在 `episode_visualizer` 的上一级目录启动：

```bash
cd ..
python3 -m http.server 9103
```

然后在浏览器打开：

```text
http://127.0.0.1:9103/episode_visualizer/
```

这样页面和数据目录都会在同一个服务根目录下。

## 6. 页面使用方式

1. 页面顶部选择任务
2. 再选择对应的 episode
3. 拖动进度条查看任意帧
4. 页面会同步更新：
   - 当前帧图片
   - 当前 subtask
   - moving instruction
   - 目标图像

## 7. 图像读取规则

页面会自动兼容两种数据组织方式：

1. 分相机目录

```text
frame_images/head_camera/episode0/frame_00000.jpg
frame_images/front_camera/episode0/frame_00000.jpg
frame_images/left_wrist_camera/episode0/frame_00000.jpg
frame_images/right_wrist_camera/episode0/frame_00000.jpg
```

2. 单目录合成帧

```text
frame_images/episode0/frame_00000.jpg
```

如果某个相机位不存在，脚本会尝试从对应的 `data/episode*.hdf5` 中导出。

## 8. 目标图像规则

目标图像定义为当前 subtask 的结束转折帧：

- 如果下一个 frame 进入了新的 subtask，那么当前 frame 就是该 subtask 的目标图像
- 如果当前 subtask 是最后一个 subtask，那么目标图像使用整个 episode 的最后一帧

例如：

- `frame 52` 是 subtask 0 的最后一帧，那么 subtask 0 的目标图像就是第 52 帧
- 最后一个 subtask 的目标图像是最后一帧

## 9. 常见问题

### 页面打不开

确认你是在 `episode_visualizer/` 的上一级目录启动的 HTTP 服务：

```bash
cd ..
python3 -m http.server 9103
```

然后访问：

```text
http://127.0.0.1:9103/episode_visualizer/
```

### 页面显示不出图片

优先检查：

- 数据是否在 `../RoboTwin2.0/`
- 对应任务下是否存在 `aloha-agilex_clean_50`
- 是否重新运行过 `python3 generate_manifest.py`

### 新增了数据但页面没更新

重新生成 `manifest.json`：

```bash
python3 generate_manifest.py
```
