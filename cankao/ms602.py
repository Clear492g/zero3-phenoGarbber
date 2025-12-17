import cv2
import time
import sys
import os
import platform

from PyQt5.QtGui import QPixmap, QImage, QPainter, QFont
from PyQt5.QtWidgets import QApplication, QWidget, QLabel, QGridLayout, QPushButton, QFileDialog, QSizePolicy
from PyQt5.QtCore import QThread, pyqtSignal, Qt


class device_current_frame_struct:
    def __init__(self):
        self.cv_img = None
        self.exposure_time = None  # 1..33000 [us]
        self.iso = None  # 100..1600
        self.fps = 0.0
        self.cam_name = None


class ClearVideoCapture(QThread):
    log = pyqtSignal(str)
    new_frame_to_ui = pyqtSignal(device_current_frame_struct)

    def __init__(self, cam_index_or_path, os_type, cam_name):
        super().__init__()
        self.cam_index_or_path = cam_index_or_path  # '/dev/video1' 3
        self.os_type = os_type  # 'linux'
        self.cam_name = cam_name  # '550'
        self.cap_cv = None
        self.current_frame = device_current_frame_struct()
        self.clear_triger_mode = 0  # 0：持续 1：软触发
        self.clear_triger = ''  # '':pass '0'：触发但不保存 'rpc':远程调用

        self.OpenCV_exposure = {
            -1: 640.0,
            -2: 320.0,
            -3: 160.0,
            -4: 80.0,
            -5: 40.0,
            -6: 20.0,
            -7: 10.0,
            -8: 5.0,
            -9: 2.5,
            -10: 1.25,
            -11: 0.625,
            -12: 0.3125,
            -13: 0.15625,
            -14: 0.078125
        }

    def run(self):
        if self.os_type == 'Windows':
            self.cap_cv = cv2.VideoCapture(self.cam_index_or_path, cv2.CAP_DSHOW)
        elif self.os_type == 'Linux':
            self.cap_cv = cv2.VideoCapture(self.cam_index_or_path, cv2.CAP_V4L2)
        print("open finished " + self.cam_name)
        print("*****************************")

        self.cap_cv.set(cv2.CAP_PROP_BACKLIGHT, 0)  # 逆光比 2为等待外触发  0为自动触发
        self.cap_cv.set(cv2.CAP_PROP_BUFFERSIZE, 1)  # 缓存
        # self.cap_cv.set(cv2.CAP_PROP_POS_FRAMES, 10) # 帧率
        # self.cap_cv.set(cv2.CAP_PROP_AUTO_EXPOSURE, 1)
        self.cap_cv.set(cv2.CAP_PROP_GAIN, 32)

        if self.cam_name == 'rgb':
            self.cap_cv.set(cv2.CAP_PROP_FRAME_WIDTH, 1600)
            self.cap_cv.set(cv2.CAP_PROP_FRAME_HEIGHT, 800)
        else:
            self.cap_cv.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
            self.cap_cv.set(cv2.CAP_PROP_FRAME_HEIGHT, 800)

        print("Setting finished " + self.cam_name)
        print("*****************************")

        print("CamThread Running " + self.cam_name)
        print("*****************************")

        while True:

            self.cap_cv.read()  # 否则慢一帧

            if self.clear_triger_mode == 0:
                start_time = time.time()
                ret, frame = self.cap_cv.read()
                if not ret:
                    print("无法读取视频流: " + self.cam_name)
                    break
                else:

                    if self.cam_name == 'rgb':
                        self.current_frame.cv_img = frame
                    else:
                        self.current_frame.cv_img = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

                    self.current_frame.cam_name = self.cam_name

                    end_time = time.time()
                    elapsed_time = end_time - start_time
                    self.current_frame.fps = 1.0 / elapsed_time

                    exposure_time = self.cap_cv.get(cv2.CAP_PROP_EXPOSURE)
                    if self.os_type == 'Windows':
                        hutter_speed_ms = self.OpenCV_exposure.get(exposure_time, 0.01)
                        self.current_frame.exposure_time = hutter_speed_ms
                    elif self.os_type == 'Linux':
                        self.current_frame.exposure_time = exposure_time
                    self.current_frame.iso = self.cap_cv.get(cv2.CAP_PROP_GAIN)
                    self.new_frame_to_ui.emit(self.current_frame)

            elif self.clear_triger_mode == 1:
                if self.clear_triger == '':
                    pass
                elif self.clear_triger == '0':
                    ret, frame = self.cap_cv.read()
                    if not ret:
                        print("无法读取视频流: " + self.cam_name)
                        break
                    else:
                        if self.cam_name == 'rgb':
                            self.current_frame.cv_img = frame
                        else:
                            self.current_frame.cv_img = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

                        self.current_frame.cam_name = self.cam_name

                        exposure_time = self.cap_cv.get(cv2.CAP_PROP_EXPOSURE)
                        if self.os_type == 'Windows':
                            hutter_speed_ms = self.OpenCV_exposure.get(exposure_time, 0.01)
                            self.current_frame.exposure_time = hutter_speed_ms
                        elif self.os_type == 'Linux':
                            self.current_frame.exposure_time = exposure_time
                        self.current_frame.iso = self.cap_cv.get(cv2.CAP_PROP_GAIN)

                        self.new_frame_to_ui.emit(self.current_frame)

                    self.clear_triger = ''

    def save_oneframe(self, path=None, quality_rgb=0):
        local_time = time.strftime('%Y%m%d-%H%M%S')
        file_path = os.path.join(path, local_time + '_' + self.cam_name + '_' + str(
            self.current_frame.exposure_time) + '_' + str(self.current_frame.iso) + ".png")
        if self.cam_name == 'rgb':
            cv2.imwrite(file_path, self.current_frame.cv_img, [cv2.IMWRITE_PNG_COMPRESSION, quality_rgb])  # 将图片保存到本目录中
        else:
            cv2.imwrite(file_path, self.current_frame.cv_img, [cv2.IMWRITE_PNG_COMPRESSION, 0])  # 将图片保存到本目录中

    def __del__(self):
        if self.cap_cv is not None:
            self.cap_cv.release()


def ClearFixCamIndex():
    os_type = platform.system()
    cropeye_s1_cams_index = {"480": None, "550": None, "660": None, "720": None, "840": None, "rgb": None}
    cameras = None
    # print("*****************************")

    if os_type == 'Windows':
        from PyCameraList.camera_device import test_list_cameras, list_video_devices, list_audio_devices
        cameras = list_video_devices()

    elif os_type == 'Linux':
        import subprocess
        import re
        def generate_cams_index():
            try:
                # 运行v4l2-ctl --list-devices命令并捕获输出
                output = subprocess.check_output(['v4l2-ctl', '--list-devices'], universal_newlines=True)
                # 从输出中提取设备名称和对应的设备路径索引
                pattern = re.compile(r'Cam(\d+).*:\s+/dev/video(\d+)')
                matches = pattern.findall(output)
                # 创建设备名称与索引的映射列表
                cams_list = [(int(video_index), f"Cam{cam_num}") for cam_num, video_index in matches]
                # 将列表按照索引排序
                cams_list.sort()
                return cams_list

            except subprocess.CalledProcessError as e:
                print(f"Error running v4l2-ctl: {e}")
                return None

        cameras = generate_cams_index()

    # print(cameras)

    for item in cameras:
        if item[1] == "YeRui-MS602-1":  # 480
            cropeye_s1_cams_index['480'] = item[0]
        if item[1] == "YeRui-MS602-2":  # 550
            cropeye_s1_cams_index['550'] = item[0]
        if item[1] == "YeRui-MS602-3":  # 660
            cropeye_s1_cams_index['660'] = item[0]
        if item[1] == "YeRui-MS602-4":  # 720
            cropeye_s1_cams_index['720'] = item[0]
        if item[1] == "YeRui-MS602-5":  # 840
            cropeye_s1_cams_index['840'] = item[0]
        if item[1] == "YeRui-MS602-6":  # rgb
            cropeye_s1_cams_index['rgb'] = item[0]

    # print(cropeye_s1_cams_index)
    # print("*****************************")
    return os_type, cropeye_s1_cams_index


class MyWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.initUI()

    def initUI(self):
        # 创建标签
        self.label_480 = QLabel('Label 480')
        self.label_550 = QLabel('Label 550')
        self.label_660 = QLabel('Label 660')
        self.label_720 = QLabel('Label 720')
        self.label_840 = QLabel('Label 840')
        self.label_rgb = QLabel('Label RGB')
        self.button_save = QPushButton('Save One Frame')

        # 创建布局
        layout = QGridLayout()

        # 将标签添加到布局的特定位置
        layout.addWidget(self.label_480, 2, 0)
        layout.addWidget(self.label_550, 2, 1)
        layout.addWidget(self.label_660, 2, 2)
        layout.addWidget(self.label_720, 3, 0)
        layout.addWidget(self.label_840, 3, 1)
        layout.addWidget(self.label_rgb, 3, 2)
        layout.addWidget(self.button_save, 1, 0)

        self.button_save.clicked.connect(self.save_img)  # 为登录按钮的clicked信号绑定自定义槽函数
        # self.button_save.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)

        self.button_select_path = QPushButton('Select Path')
        self.button_select_path.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        layout.addWidget(self.button_select_path, 1, 1)
        self.button_select_path.clicked.connect(self.select_path)

        self.button_Triger = QPushButton('Triger Test')
        self.button_Triger.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        layout.addWidget(self.button_Triger, 1, 2)
        self.button_Triger.clicked.connect(self.triger_test)

        self.label_selected_path = QLabel('Selected Path: ')
        layout.addWidget(self.label_selected_path, 0, 0, 1, 3)
        self.label_selected_path.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

        # 设置主窗口布局
        self.setLayout(layout)

        self.setGeometry(300, 300, 600, 300)
        self.setWindowTitle('CropEye S3 RunDemo Fix ARM64')
        self.show()

    def updateLabel(self, device_current_frame_struct):
        if device_current_frame_struct.cam_name == '480' or device_current_frame_struct.cam_name == '550' or device_current_frame_struct.cam_name == '660' or device_current_frame_struct.cam_name == '720' or device_current_frame_struct.cam_name == '840':
            height, width = device_current_frame_struct.cv_img.shape
            q_img = QImage(device_current_frame_struct.cv_img.data, width, height,
                           device_current_frame_struct.cv_img.strides[0], QImage.Format_Grayscale8)
        elif device_current_frame_struct.cam_name == 'rgb':
            # 彩色图

            height, width, channel = device_current_frame_struct.cv_img.shape
            bytes_per_line = 3 * width
            q_img = QImage(device_current_frame_struct.cv_img.data, width, height, bytes_per_line, QImage.Format_BGR888)

        painter = QPainter(q_img)
        painter.setFont(QFont("Arial", 30))
        painter.setPen(Qt.white)
        painter.drawText(10, 50, f"FPS: {device_current_frame_struct.fps:.2f}")
        painter.drawText(10, 100, f"EPT: {device_current_frame_struct.exposure_time:.5f}" + 'ms')
        painter.drawText(10, 150, f"GAIN: {device_current_frame_struct.iso:.0f}")
        painter.end()

        if device_current_frame_struct.cam_name == 'rgb':
            pixmap = QPixmap.fromImage(q_img).scaled(self.label_rgb.size(), Qt.KeepAspectRatio)
        else:
            pixmap = QPixmap.fromImage(q_img).scaled(self.label_480.size(), Qt.KeepAspectRatio)

        if device_current_frame_struct.cam_name == '480':
            self.label_480.setPixmap(pixmap)
        elif device_current_frame_struct.cam_name == '550':
            self.label_550.setPixmap(pixmap)
        elif device_current_frame_struct.cam_name == '660':
            self.label_660.setPixmap(pixmap)
        elif device_current_frame_struct.cam_name == '720':
            self.label_720.setPixmap(pixmap)
        elif device_current_frame_struct.cam_name == '840':
            self.label_840.setPixmap(pixmap)
        elif device_current_frame_struct.cam_name == 'rgb':
            self.label_rgb.setPixmap(pixmap)

    def save_img(self):
        selected_path = self.label_selected_path.text().split(': ')[-1]  # 提取路径信息
        if selected_path:
            for item in cropeye_s1_cv_thread_dict:
                cropeye_s1_cv_thread_dict[item].save_oneframe(selected_path)

    def triger_test(self):
        for item in cropeye_s1_cv_thread_dict:
            cropeye_s1_cv_thread_dict[item].clear_triger = '0'

    def select_path(self):
        # 使用QFileDialog获取用户选择的文件夹路径
        options = QFileDialog.Options()
        options |= QFileDialog.ShowDirsOnly
        folder_path = QFileDialog.getExistingDirectory(self, "Select Directory", options=options)

        # 更新显示路径的标签
        if folder_path:
            self.label_selected_path.setText(f'Selected Path: {folder_path}')

    def closeEvent(self, event):
        for item in cropeye_s1_cv_thread_dict:
            cropeye_s1_cv_thread_dict[item].__del__()
        self.quit()




if __name__ == '__main__':
    app = QApplication(sys.argv)
    window = MyWindow()

    os_type, cropeye_s1_cams_index = ClearFixCamIndex()  # {'480': 3, '550': 0, '660': 2, '720': 1, '840': 5, 'rgb': 6}
    cropeye_s1_cv_thread_dict = {"480": None, "550": None, "660": None, "720": None, "840": None, "rgb": None}
    for item in cropeye_s1_cv_thread_dict:
        cropeye_s1_cv_thread_dict[item] = ClearVideoCapture(cropeye_s1_cams_index[item], os_type, item)
        cropeye_s1_cv_thread_dict[item].start()
        cropeye_s1_cv_thread_dict[item].new_frame_to_ui.connect(window.updateLabel)

    sys.exit(app.exec_())
