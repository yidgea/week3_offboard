## 开发环境
Ubuntu 20.04 LTS
ROS Noetic
PX4-Autopilot v1.14.3
MAVROS
Gazebo11（Gazebo Classic）
## 完整启动流程
### 终端1：PX4 SITL + Gazebo图形仿真
```bash
cd ~/PX4-Autopilot
rm -rf build
export LIBGL_ALWAYS_SOFTWARE=1
export GAZEBO_MODEL_PATH=${PWD}/Tools/simulation/gazebo-classic/sitl_gazebo/models
make px4_sitl gazebo
```
### 终端 2：启动 MAVROS
```bash
source ~/week3_ws/devel/setup.bash
roslaunch mavros px4.launch fcu_url:="udp://:14540@127.0.0.1:14557"
```
### 终端 3：验证通信链路
```bash
运行
source ~/week3_ws/devel/setup.bash
rostopic echo /mavros/state
```
### 终端 4：运行 Offboard 航线控制节点
```bash
source ~/week3_ws/devel/setup.bash
rosrun week3_offboard offboard_square.py
```
## 话题说明
### /mavros/setpoint_position/local (Publisher)
发布 ENU 坐标系目标位置指令。
PX4 进入 Offboard 模式后持续跟踪该话题，是位置控制核心通道；
程序启动阶段持续发送该话题，满足 PX4 “先收到 setpoint 才能切 Offboard” 强制规则。
### /mavros/state (Subscriber)
接收飞控状态：连接状态、当前飞行模式、电机解锁状态。
作用：实现【飞控未连接，禁止执行解锁】异常保护。
### ROS Service 双向调用
***/mavros/set_mode***
服务类型：SetMode；用于切换 LOITER / OFFBOARD / AUTO.LAND。
代码内置：OFFBOARD 模式切换失败自动多次重试逻辑。
****/mavros/cmd/arming***
服务类型：CommandBool；true = 解锁电机，false = 上锁。
## 问题
### 1.MAVROS 启动立刻闪退
原因：缺少 GeographicLib 地理数据集
解决：运行 install_geographiclib_datasets.sh 脚本安装。
### 2.Gazebo 窗口不弹出
原因：VMware 虚拟机图形渲染冲突；
解决：使用环境变量软渲染 export LIBGL_ALWAYS_SOFTWARE=1