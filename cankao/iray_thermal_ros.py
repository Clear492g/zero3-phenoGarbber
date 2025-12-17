#!/usr/bin/env python3
import cv2
import numpy as np
import os
import matplotlib.pyplot as plt

from sensor_msgs.msg import Image
from thermal_cam.msg import TemperatureMatrix
from cv_bridge import CvBridge
import rospy
from std_msgs.msg import Header

import pyudev

def find_camera_device(vid, pid):
    context = pyudev.Context()
    devices = context.list_devices(subsystem='video4linux')

    for device in devices:
        try:
            device_vid = int(device.get('ID_VENDOR_ID'), 16)
            device_pid = int(device.get('ID_MODEL_ID'), 16)

            if device_vid == vid and device_pid == pid:
                # 输出 VID 和 PID
                print(f"Found Camera: VID=0x{device_vid:04X}, PID=0x{device_pid:04X}")

                # 输出该设备其他相关信息
                print(f"Manufacturer: {device.get('ID_VENDOR')}")
                print(f"Product: {device.get('ID_MODEL')}")
                print(f"Serial: {device.get('ID_SERIAL_SHORT')}")
                print(f"Device Node: {device.device_node}")

                return device.device_node
        except (TypeError, ValueError):
            # 忽略无效的 VID 或 PID
            pass

    return None

def uyvy_to_rgb(uyvy):
    uyvy = np.array(uyvy, dtype=np.uint8)
    y = uyvy[:, 1::2]
    u = uyvy[:, ::4]
    v = uyvy[:, 2::4]
    u = np.repeat(u, 2, axis=1)
    v = np.repeat(v, 2, axis=1)
    r = y + 1.402 * (v - 128)
    g = y - 0.344136 * (u - 128) - 0.714136 * (v - 128)
    b = y + 1.772 * (u - 128)
    rgb_data = np.stack((r, g, b), axis=2).astype(np.uint8)
    return rgb_data

def calculate_temperature_matrix(temp_data):
    height, raw_width = temp_data.shape
    width = raw_width // 2  # 每两个字节代表一个温度值
    temp_bytes = temp_data.reshape((-1, 2))  # 将二维矩阵转换为一维数组，并每两个字节一组
    t_integers = (temp_bytes[:,0] + (temp_bytes[:,1]*256)) #每个温度值占用2个字节,如[186，11]-> 11*2^8+186
    temperature_matrix = (t_integers / 10 - 273.2).reshape((height,width))  # 转换为温度矩阵
    return temperature_matrix


if __name__ == '__main__':
    rospy.init_node('camera_publisher_node', anonymous=True)

    # M3lite热相机 VID和PID  linux中用lsusb中终端查询，每一个USB的唯一ID号
    target_vid = 0x3474
    target_pid = 0x750e
    
    target_vid_1 = 0x0424
    target_pid_1 = 0x6000
   
    # 查找摄像头设备
    camera_device_node = find_camera_device(target_vid, target_pid)
    if not camera_device_node:
        camera_device_node = find_camera_device(target_vid_1, target_pid_1)
    
    if camera_device_node:
        print("Camera found:", camera_device_node, flush=True)
        # Create a VideoCapture object
        cap = cv2.VideoCapture(camera_device_node, cv2.CAP_V4L2)
        cap.set(cv2.CAP_PROP_FPS,25)#不设置，默认25帧/s
        # 禁用自动将捕获的图像转换为RGB格式，这通常是必要的，因为后面的代码会手动处理UYVY到RGB的转换。
        cap.set(cv2.CAP_PROP_CONVERT_RGB, 0)

        pub_image = rospy.Publisher('/iray_camera_image', Image, queue_size=10)
        pub_matrix = rospy.Publisher('/iray_camera_Matrix', TemperatureMatrix, queue_size=10)
        pub_image_raw = rospy.Publisher('/iray_camera_image_raw', Image, queue_size=10)
        rate = rospy.Rate(25) # 设置发布频率5Hz,一秒发布25帧
        bridge = CvBridge()
        
        while not rospy.is_shutdown():
            # Capture frame-by-frame
            try:
                ret, frame = cap.read()

                # Check if the frame was successfully captured
                if not ret:
                    print("Failed to capture frame", flush=True)
                    break

                # frame resolution:  512(256*2) * 192 -> 1280(640*2)*512
                #  height, width, _ = frame.shape
                data = np.reshape(frame, (512, -1))
                uyvy_data = data[:, 0:1280]
                # print('uyvy: ',  uyvy_data)
                temp_data = data[:, 1280:2560]
                # Display the frame
                rgb_image_raw = uyvy_to_rgb(uyvy_data)
                
                rgb_image = cv2.applyColorMap(rgb_image_raw, cv2.COLORMAP_JET)
                temperature_matrix = calculate_temperature_matrix(temp_data)
                
                ros_image_raw = bridge.cv2_to_imgmsg(rgb_image_raw, encoding="bgr8") # 将图像转换为ROS消息格式
                ros_image = bridge.cv2_to_imgmsg(rgb_image,encoding="bgr8") # 将

                # 构建二维数组数据
                rows = 512
                cols = 640
                matrix_data = temperature_matrix

                # 将numpy数组转换为平坦一维数组
                flat_data = matrix_data.flatten()

                # 创建并填充自定义消息
                matrix_msg = TemperatureMatrix()
                matrix_msg.temprature_data = list(flat_data) # 将numpy数组转换为Python列表
                matrix_msg.rows = rows
                matrix_msg.cols = cols
                ros_image.header.stamp = rospy.Time.now()
                ros_image.header.frame_id="iray_frame"
                ros_image_raw.header.stamp=rospy.Time.now()
                ros_image_raw.header.frame_id="iray_frame"
                matrix_msg.header.stamp=rospy.Time.now()
                matrix_msg.header.frame_id="iray_frame"

                # 发布消息
                pub_matrix.publish(matrix_msg)
                # rospy.loginfo("Published:\n %s", matrix_data)

                pub_image.publish(ros_image) # 发布伪彩色图像消息
                pub_image_raw.publish(ros_image_raw) # 发布原生图像消息
                rate.sleep()
            except Exception as e:
                rospy.logerr("Error: %s",str(e))
        cap.release()
    else:
        print("Camera not found.")
    
