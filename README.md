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
名称	         颜色	 坐标 (x,y,z)	 半径	 高度
red_obstacle	红色	(1.8, 1.8, 0)	0.3 m	5.0 m
green_obstacle	绿色	(-1.8, 1.8, 0)	0.3 m	5.0 m
blue_no_fly	    蓝色	(0, -2.2, 0)	0.5 m	3.0 m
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
## Gazebo障碍物仿真场景
![Gazebo场景截图](img/gazebo_scene.png)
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

