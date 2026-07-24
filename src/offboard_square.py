#!/usr/bin/env python3
import rospy
import signal
import sys
from geometry_msgs.msg import PoseStamped
from mavros_msgs.msg import State, PositionTarget
from mavros_msgs.srv import CommandBool, CommandBoolRequest, SetMode, SetModeRequest
from threading import Thread

# 全局变量
current_state = State()
target_pose = PoseStamped()
is_exit = False
rate = None

def sigint_handler(signum, frame):
    """任务6：Ctrl+C 安全退出处理"""
    global is_exit
    rospy.logwarn("收到Ctrl+C，启动安全降落！")
    is_exit = True
    land_req = SetModeRequest()
    land_req.custom_mode = "AUTO.LAND"
    setmode_client.call(land_req)
    rospy.sleep(3)
    sys.exit(0)

def state_callback(msg):
    global current_state
    current_state = msg

def switch_offboard():
    """模式切换失败重试逻辑"""
    max_retry = 10
    retry_cnt = 0
    while retry_cnt < max_retry and not rospy.is_shutdown() and not is_exit:
        mode_req = SetModeRequest()
        mode_req.custom_mode = "OFFBOARD"
        resp = setmode_client.call(mode_req)
        if resp.mode_sent:
            rospy.loginfo("✅ OFFBOARD 模式切换成功")
            return True
        retry_cnt += 1
        rospy.logwarn(f"切换OFFBOARD失败，重试 {retry_cnt}/{max_retry}")
        rate.sleep()
    rospy.logerr("❌ OFFBOARD模式切换多次失败！终止任务")
    return False

if __name__ == "__main__":
    signal.signal(signal.SIGINT, sigint_handler)
    rospy.init_node("offboard_square_flight")

    state_sub = rospy.Subscriber("/mavros/state", State, state_callback)
    local_pos_pub = rospy.Publisher("/mavros/setpoint_position/local", PoseStamped, queue_size=10)

    rospy.wait_for_service("/mavros/cmd/arming")
    arm_client = rospy.ServiceProxy("/mavros/cmd/arming", CommandBool)

    rospy.wait_for_service("/mavros/set_mode")
    setmode_client = rospy.ServiceProxy("/mavros/set_mode", SetMode)

    rate = rospy.Rate(20)

    # =========异常规则1：等待连接，未连接绝不解锁=========
    rospy.loginfo("等待MAVROS连接PX4...")
    while not rospy.is_shutdown() and not current_state.connected and not is_exit:
        rate.sleep()
    if is_exit:
        sys.exit(0)
    rospy.loginfo("✅ MAVROS 已连接 PX4")

    # 航线定义 ENU坐标系
    way_points = [
        [0.0, 0.0, 2.0],   # 起飞悬停点
        [2.0, 0.0, 2.0],   # 正方形顶点1
        [2.0, 2.0, 2.0],   # 正方形顶点2
        [0.0, 2.0, 2.0],   # 正方形顶点3
        [0.0, 0.0, 2.0]    # 返回起点
    ]

    target_pose.pose.position.x = way_points[0][0]
    target_pose.pose.position.y = way_points[0][1]
    target_pose.pose.position.z = way_points[0][2]

    # PX4强制条件：预发送setpoint 2秒
    rospy.loginfo("持续下发目标点，准备切入Offboard模式...")
    for _ in range(40):
        local_pos_pub.publish(target_pose)
        rate.sleep()

    # 切换OFFBOARD（自带重试）
    if not switch_offboard():
        sys.exit(1)

    # 解锁ARM
    arm_req = CommandBoolRequest()
    arm_req.value = True
    arm_client.call(arm_req)
    rospy.loginfo("发送解锁指令")

    # 1.起飞悬停5秒
    rospy.loginfo("起飞至高度2m，悬停5s")
    t_start = rospy.Time.now()
    while (rospy.Time.now() - t_start) < rospy.Duration(5.0) and not is_exit:
        local_pos_pub.publish(target_pose)
        rate.sleep()

    # 2.依次遍历正方形航点
    for i in range(1, len(way_points)):
        if is_exit:
            break
        target_pose.pose.position.x = way_points[i][0]
        target_pose.pose.position.y = way_points[i][1]
        target_pose.pose.position.z = way_points[i][2]
        rospy.loginfo(f"飞向航点{i}: x={way_points[i][0]}, y={way_points[i][1]}")

        t_point = rospy.Time.now()
        while (rospy.Time.now() - t_point) < rospy.Duration(5.0) and not is_exit:
            local_pos_pub.publish(target_pose)
            rate.sleep()

    # 航线完成自动降落
    if not is_exit:
        rospy.loginfo("✅航线任务全部完成，执行AUTO.LAND降落")
        land_req = SetModeRequest()
        land_req.custom_mode = "AUTO.LAND"
        setmode_client.call(land_req)

    rospy.spin()
