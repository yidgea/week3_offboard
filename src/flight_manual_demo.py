#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import rospy
import signal
import sys
import math
import csv
import os
from geometry_msgs.msg import PoseStamped
from mavros_msgs.msg import State
from mavros_msgs.srv import CommandBool, CommandBoolRequest, SetMode, SetModeRequest

# 全局变量
current_state = State()
current_pose = PoseStamped()
is_exit = False
rate = None

arm_srv = None
set_mode_srv = None
local_pub = None

# 挑战项参数
MIN_ALTITUDE = 1.0          # 最低飞行高度 (m)
ERR_THRESHOLD = 0.5         # 航点到达误差阈值 (m)
OBSTACLE_SAFE_RADIUS = 0.8  # 障碍物安全半径 (m)

# 障碍物坐标（与 world 中的三个圆柱对应）
OBSTACLES = [
    (1.8, 1.8),    # 红色
    (-1.8, 1.8),   # 绿色
    (0.0, -2.2)    # 蓝色
]

# CSV 数据记录
csv_file = None
csv_writer = None

def sigint_handler(signum, frame):
    """Ctrl+C 安全降落退出"""
    global is_exit
    rospy.logwarn("⚠️ Ctrl+C 触发，安全降落！")
    is_exit = True
    if set_mode_srv:
        try:
            set_mode_srv(SetModeRequest(custom_mode="AUTO.LAND"))
            rospy.sleep(3)
        except:
            pass
    sys.exit(0)

def state_cb(msg):
    global current_state
    current_state = msg

def local_pos_cb(msg):
    """订阅本地位置，同时写入CSV"""
    global current_pose, csv_writer
    current_pose = msg
    t = msg.header.stamp.to_sec()
    csv_writer.writerow([t,
                         msg.pose.position.x,
                         msg.pose.position.y,
                         msg.pose.position.z])

def check_obstacle_distance():
    """检查当前位置是否太靠近障碍物"""
    px = current_pose.pose.position.x
    py = current_pose.pose.position.y
    for ox, oy in OBSTACLES:
        if math.hypot(px - ox, py - oy) < OBSTACLE_SAFE_RADIUS:
            rospy.logwarn(f"⚠️ 接近障碍物({ox},{oy})，悬停等待")
            return True
    return False

def send_setpoint_safe(x, y, z):
    """安全发送 setpoint，带高度保护和障碍规避"""
    safe_z = max(z, MIN_ALTITUDE)  # 高度不低于1m

    # 如果离障碍物太近，原地悬停
    if check_obstacle_distance():
        sp = PoseStamped()
        sp.pose.position.x = current_pose.pose.position.x
        sp.pose.position.y = current_pose.pose.position.y
        sp.pose.position.z = max(current_pose.pose.position.z, MIN_ALTITUDE)
        local_pub.publish(sp)
        rate.sleep()
        return

    sp = PoseStamped()
    sp.header.stamp = rospy.Time.now()
    sp.pose.position.x = x
    sp.pose.position.y = y
    sp.pose.position.z = safe_z
    local_pub.publish(sp)
    rate.sleep()

def wait_until_reached(tar_x, tar_y, tar_z, timeout=15.0):
    """等待无人机到达目标点（误差<0.5m），持续发送 setpoint"""
    start_time = rospy.Time.now()
    while not is_exit:
        err = math.sqrt((current_pose.pose.position.x - tar_x)**2 +
                        (current_pose.pose.position.y - tar_y)**2 +
                        (current_pose.pose.position.z - tar_z)**2)
        if err <= ERR_THRESHOLD:
            rospy.loginfo(f"✅ 抵达航点，误差 {err:.2f}m")
            return True
        if (rospy.Time.now() - start_time).to_sec() > timeout:
            rospy.logwarn("⚠️ 航点超时未到达")
            return False
        send_setpoint_safe(tar_x, tar_y, tar_z)
    return False

if __name__ == "__main__":
    # 注册 Ctrl+C 处理
    signal.signal(signal.SIGINT, sigint_handler)
    rospy.init_node("flight_obstacle_task")

    # 打开 CSV 文件记录位置数据
    csv_file = open(os.path.expanduser('~/flight_data.csv'), 'w', newline='')
    csv_writer = csv.writer(csv_file)
    csv_writer.writerow(['time', 'x', 'y', 'z'])

    # 订阅
    state_sub = rospy.Subscriber("/mavros/state", State, state_cb)
    local_sub = rospy.Subscriber("/mavros/local_position/pose", PoseStamped, local_pos_cb)
    local_pub = rospy.Publisher("/mavros/setpoint_position/local", PoseStamped, queue_size=10)

    # 等待服务
    rospy.wait_for_service("/mavros/cmd/arming")
    arm_srv = rospy.ServiceProxy("/mavros/cmd/arming", CommandBool)
    rospy.wait_for_service("/mavros/set_mode")
    set_mode_srv = rospy.ServiceProxy("/mavros/set_mode", SetMode)

    rate = rospy.Rate(20)

    # 1. 等待连接
    rospy.loginfo("等待飞控连接...")
    while not current_state.connected and not is_exit:
        rate.sleep()
    if is_exit:
        sys.exit(0)
    rospy.loginfo("✅ 飞控已连接")

    # 2. 预热 setpoint（Offboard 切换必要条件）
    rospy.loginfo("发送初始 setpoint …")
    for _ in range(40):
        sp = PoseStamped()
        sp.pose.position.x = 0.0
        sp.pose.position.y = 0.0
        sp.pose.position.z = 2.0
        local_pub.publish(sp)
        rate.sleep()

    # 3. 切换 OFFBOARD 模式（带重试和状态确认）
    offboard_retry = 0
    switched = False
    while offboard_retry < 10 and not is_exit:
        resp = set_mode_srv(SetModeRequest(custom_mode="OFFBOARD"))
        if resp.mode_sent:
            rospy.loginfo("OFFBOARD 指令已发送，等待切换...")
            # 持续发送 setpoint 并等待 2 秒，确保飞控真正进入 OFFBOARD
            t0 = rospy.Time.now()
            while (rospy.Time.now() - t0).to_sec() < 2.0 and not is_exit:
                sp = PoseStamped()
                sp.pose.position.x = 0.0
                sp.pose.position.y = 0.0
                sp.pose.position.z = 2.0
                local_pub.publish(sp)
                rate.sleep()
            if current_state.mode == "OFFBOARD":
                rospy.loginfo("✅ OFFBOARD 模式切换成功")
                switched = True
                break
        offboard_retry += 1
        rate.sleep()

    if not switched:
        rospy.logerr("❌ OFFBOARD 多次切换失败，任务终止")
        csv_file.close()
        sys.exit(1)

    # 4. 等待外部强制解锁（由用户在 PX4 终端执行 commander arm -f）
    rospy.loginfo("请在 PX4 终端执行 'commander arm -f' 强制解锁...")
    while not current_state.armed and not is_exit:
        sp = PoseStamped()
        sp.pose.position.x = 0.0
        sp.pose.position.y = 0.0
        sp.pose.position.z = 2.0
        local_pub.publish(sp)
        rate.sleep()

    rospy.loginfo("✅ 检测到解锁，准备起飞")

    # 5. 起飞至 2m，悬停 5 秒
    rospy.loginfo("🚀 起飞至 2m，悬停 5s")
    t_start = rospy.Time.now()
    while (rospy.Time.now() - t_start).to_sec() < 5.0 and not is_exit:
        send_setpoint_safe(0.0, 0.0, 2.0)
    wait_until_reached(0.0, 0.0, 2.0)

    # 6. 正方形航线（四个航点，自动避障）
    waypoints = [
        [2.5, -1.5, 2.0],
        [2.5,  2.5, 2.0],
        [-2.5, 2.5, 2.0],
        [-2.5,-1.5, 2.0]
    ]

    for wp in waypoints:
        if is_exit:
            break
        x, y, z = wp
        rospy.loginfo(f"✈️ 飞向航点 ({x}, {y})")
        wait_until_reached(x, y, z)   # 到达航点（误差<0.5m）
        # 到位后悬停 2 秒
        t_hover = rospy.Time.now()
        while (rospy.Time.now() - t_hover).to_sec() < 2.0 and not is_exit:
            send_setpoint_safe(x, y, z)

    # 7. 返回原点
    rospy.loginfo("🏠 返回起飞原点")
    wait_until_reached(0.0, 0.0, 2.0)
    t_hover = rospy.Time.now()
    while (rospy.Time.now() - t_hover).to_sec() < 2.0 and not is_exit:
        send_setpoint_safe(0.0, 0.0, 2.0)

    # 8. 自动降落
    if not is_exit:
        rospy.loginfo("🛬 执行 AUTO.LAND 降落")
        set_mode_srv(SetModeRequest(custom_mode="AUTO.LAND"))
        while current_state.armed and not is_exit:
            rospy.sleep(0.5)
        rospy.loginfo("已上锁，任务结束")

    csv_file.close()
    rospy.loginfo("✅ CSV 已保存至 ~/flight_data.csv")
