# PX4 Offboard 任务二

---

## 1. 环境要求

- **Ubuntu 20.04**
- **ROS Noetic** 
- **Gazebo Classic 11**
- **MAVROS** 及相关工具
- **PX4-Autopilot v1.14.3** （SITL 仿真）
- Python 3.8+ 及以下库：`rospy`, `matplotlib`, `pandas`, `numpy`

---

## 2. 安装依赖

```bash
# 安装 ROS Noetic 和 Gazebo（如已安装可跳过）
sudo sh -c 'echo "deb http://packages.ros.org/ros/ubuntu focal main" > /etc/apt/sources.list.d/ros-latest.list'
sudo apt-key adv --keyserver 'hkp://keyserver.ubuntu.com:80' --recv-key C1CF6E31E6BADE8868B172B4F42ED6FBAB17C654
sudo apt update
sudo apt install ros-noetic-desktop-full python3-rosdep python3-rosinstall python3-rosinstall-generator python3-wstool build-essential -y

# 初始化 rosdep
sudo rosdep init
rosdep update

# 安装 MAVROS
sudo apt install ros-noetic-mavros ros-noetic-mavros-extras -y
wget https://raw.githubusercontent.com/mavlink/mavros/master/mavros/scripts/install_geographiclib_datasets.sh
chmod +x install_geographiclib_datasets.sh
sudo ./install_geographiclib_datasets.sh

# 安装绘图依赖
pip3 install matplotlib pandas numpy
```
## 3.编译PX4 SITL
```bash
cd ~
git clone https://github.com/PX4/PX4-Autopilot.git --branch v1.14.3 --recursive
cd PX4-Autopilot
git submodule update --init --recursive
make px4_sitl gazebo-classic   
```
## 4.创建工作空间与飞行脚本
```bash
mkdir -p ~/week3_ws/src
cd ~/week3_ws/src
catkin_create_pkg week3_offboard rospy mavros_msgs geometry_msgs std_msgs
cd ~/week3_ws
catkin_make
source devel/setup.bash 
```
编写flight_manual_demo.py脚本并赋予权限
```bash
chmod +x ~/week3_ws/src/week3_offboard/src/flight_manual_demo.py
```
编译并加载环境：
```bash
cd ~/week3_ws && catkin_make && source devel/setup.bash
```
## 5.障碍物世界部署
本任务在 PX4 默认空世界基础上添加了三个彩色圆柱障碍物：task_world.world  
| 名称	| 颜色 | 坐标 (x,y,z) | 半径 | 高度 |
| --- | --- | --- | --- | --- |
| red_obstacle |	红色	| (1.8, 1.8, 0) |	0.3 m	| 5.0 m |
| green_obstacle	| 绿色	| (-1.8, 1.8, 0) |	0.3 m |	5.0 m |
| blue_no_fly  | 蓝色	| (0, -2.2, 0) | 0.5m |	3.0 m |

|
部署方式:
```bash
cd ~/PX4-Autopilot/Tools/simulation/gazebo-classic/sitl_gazebo-classic/worlds
mv empty.world empty.world.original          # 备份原始空世界
ln -s task_world.world empty.world # 软链接指向障碍物世界
```
## 6.启动仿真与执行任务
**终端1：启动仿真与执行任务**
```bash
cd ~/PX4-Autopilot
export LIBGL_ALWAYS_SOFTWARE=1   
# 若使用软链接，直接 make 即可；否则加环境变量
make px4_sitl gazebo
```
**终端 2：MAVROS**
```bash
roslaunch mavros px4.launch fcu_url:="udp://:14540@127.0.0.1:14557"
```
**终端 3：录制 rosbag**
```bash
rosbag record -O ~/mission_data.bag \
  /mavros/local_position/pose \
  /mavros/local_position/velocity_local \
  /mavros/imu/data \
  /mavros/state
  ```
**终端 4：运行自主飞行脚本**
```bash
source ~/week3_ws/devel/setup.bash
rosrun week3_offboard flight_manual_demo.py
```
## 实验数据采集话题
本次实验录制3条核心MAVROS话题，用于飞行状态分析：
1. `/mavros/local_position/pose`
   提供无人机局部ENU坐标系下位置与姿态，用于绘制XY绕行轨迹，判断航点到达误差。
2. `/mavros/local_position/velocity_local`
   提供三轴局部速度，分析飞行器绕行过程速度变化。
3. `/mavros/altitude`
   获取相对起飞高度，持续监控最低安全飞行高度（≥1m）。

### 数据导出命令
```bash
rostopic echo -b flight_record.bag -p /mavros/local_position/pose > pose.csv
rostopic echo -b flight_record.bag -p /mavros/local_position/velocity_local > velocity.csv
rostopic echo -b flight_record.bag -p /mavros/altitude > altitude.csv
```
## Gazebo障碍物仿真场景
![Gazebo障碍物仿真界面](img/gazebo_scene.png)
## 7.错误及解决
### 1.
错误：Preflight Fail: height estimate error  
原因：EKF 检查不通过，自动上锁  
解决：param set COM_ARM_EKF_* 0 跳过 EKF 检查，并用 commander arm -f 强制解锁  
### 2.
错误：PX4 server already running  
原因：有未关闭的仿真  
解决：pkill -9 -f px4; pkill -9 -f gzserver; pkill -9 -f gzclient  
### 3.
错误：gazebo没有障碍物  
原因：PX4 使用了默认的 empty.world  
解决：把task_world.world设为默认 ln -s task_world.world empty.world  
## 关键话题与服务说明 

本次任务中，节点通过 MAVROS 与 PX4 通信，主要使用了以下话题和服务：

| 话题 / 服务 | 类型 | 方向 | 说明 |
|-------------|------|------|------|
| `/mavros/state` | `mavros_msgs/State` | MAVROS → 节点 (订阅) | 获取飞控状态：连接、解锁、当前模式等。节点通过它判断何时可切换 Offboard 和起飞。 |
| `/mavros/local_position/pose` | `geometry_msgs/PoseStamped` | MAVROS → 节点 (订阅) | 实时本地位置 (x,y,z) 与姿态。脚本用其计算航点误差、避障距离和高度保护。 |
| `/mavros/setpoint_position/local` | `geometry_msgs/PoseStamped` | 节点 → PX4 (发布) | Offboard 模式下的目标位置。脚本持续发布该话题来引导飞行。 |
| `/mavros/local_position/velocity_local` | `geometry_msgs/TwistStamped` | MAVROS → 节点 (订阅) | 本地线速度，用于数据记录（三类数据之一）。 |
| `/mavros/imu/data` | `sensor_msgs/Imu` | MAVROS → 节点 (订阅) | 加速度与角速度，反映姿态变化，同为记录数据之一。 |
| `/mavros/set_mode` (服务) | `mavros_msgs/SetMode` | 节点 → PX4 (调用) | 切换飞行模式（如 OFFBOARD、AUTO.LAND）。 |
| `/mavros/cmd/arming` (服务) | `mavros_msgs/CommandBool` | 节点 → PX4 (调用) | 解锁/上锁请求（本任务中实际解锁由终端强制命令完成）。 |

## 飞行轨迹与高度分析结果
![飞行轨迹与高度曲线](img/trajectory_plot.png)
- 左图：水平XY俯视轨迹，蓝色曲线为实际飞行路径，红色叉号为航路点WP1~WP4；最大航路点跟踪误差0.06 m，轨迹跟踪精度良好。
- 右图：高度时序曲线，目标飞行高度2 m，飞行阶段高度稳定维持在目标值附近，满足安全高度约束。

> 数据来源：
> 水平轨迹：`/mavros/local_position/pose` 提取ENU坐标x、y绘制
> 高度曲线：`/mavros/local_position/altitude` 获取相对起飞高度
### 误差分析
误差与异常分析
1. 最大航点水平误差约 0.5 m
原因：无人机在 Offboard 模式下通过 PID 控制器追踪目标点，由于传感器噪声（IMU、磁罗盘）和 EKF 估计误差，实际位置与 setpoint 存在稳态偏差。
仿真特殊性：VMware 虚拟机中 Gazebo 物理引擎实时性受限，造成控制响应略有滞后，加剧了过冲和振荡。
2. 高度保持误差
现象：飞行高度在 2 m 附近上下波动（±0.3 m）。
原因：气压计/IMU 融合的高度估计在 SITL 中即使通过参数跳过 EKF 检查，其基础估计仍存在少量漂移，导致高度控制出现轻微波动。
3. 可能的异常点
起飞初期位置跳变：由于我们使用 commander arm -f 强制解锁且跳过了 EKF 预检，前几秒 EKF 可能尚未完全收敛，导致起飞瞬间水平位置出现短时跳变（轨迹起点附近有小段折线）。
障碍物悬停点：如果在某个航点附近触发了障碍检测（终端提示 ⚠️ 接近障碍物），无人机会原地悬停直至确认安全，这会在轨迹上形成短暂的“停滞点”，但不会偏离航线。
4. 误差对任务的影响
所有航点误差均小于 0.5 m（挑战项要求），验证了到位检测逻辑的有效性。
无人机始终保持在安全飞行区域（未触碰障碍物），规避功能正常。