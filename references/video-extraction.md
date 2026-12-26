# 攻略视频与实机录屏扒轴指南 (`video-extraction.md`)

借鉴 `okww-axis` 的视频分析工作流，适配 `ok-nte` 自带的 OpenCV (`cv2`) 环境。

## 1. 先查视频基础信息
```powershell
& 'F:\Software\ok-nte\data\apps\ok-nte\python\python.exe' C:\Users\ZhenWang\.gemini\config\skills\oknte-axis\scripts\video_probe.py info <video.mp4>
```
确认分辨率（1080p / 2K）、FPS 和总时长。

## 2. 抽单帧看布局，再抽拼图（Contact Sheet）定时间轴
```powershell
# 在关键区间按 0.25s 或 0.5s 抽九宫格带时间戳拼图
& 'F:\Software\ok-nte\data\apps\ok-nte\python\python.exe' C:\Users\ZhenWang\.gemini\config\skills\oknte-axis\scripts\video_probe.py sheet <video.mp4> --start 12.0 --end 24.0 --step 0.5 --cols 4 --out sheet.jpg
```
直接用 `read_file` 查看 `sheet.jpg`：
- 记录每次**切人时刻**（右侧头像栏高亮切换帧）；
- 记录每次**技能按下 → 进 CD / 图标变灰**的精确间隔（算出技能前摇+确认耗时）；
- 记录**大招演出起止帧**（HUD 消失 → HUD 恢复，算出真实冻结秒数）；
- 记录**技能后摇 / 可派生切人时刻**（避免直接套用游戏面板数字导致的卡顿）。

## 3. 结合 `ok-script.log` 双向核对
- 攻略视频用于定**理论手法顺序与大致窗口**；
- 实机跑 1 把后用 `run_report.py` 读 `ok-script.log`，把每一段耗时替换为本机帧率/延迟下的真实秒数。
