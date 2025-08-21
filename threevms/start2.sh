#!/bin/bash

# --- 脚本配置 ---
LOG_FILE="nohup1.out"
ZONE1_VIRTIO_CFG="./zone1/zone1-linux-virtio.json"
ZONE1_CFG="./zone1/zone1-linux.json"
SCREEN_SESSION_NAME="zone1_serial"

# --- 脚本主体 ---

echo "--- 第1步: 清理并准备环境 ---"
rm -f $LOG_FILE
insmod ./hvisor.ko
echo "hvisor.ko 模块已加载。"

echo "--- 第2步: 在后台启动hvisor virtio后端 ---"
nohup ./hvisor virtio start $ZONE1_VIRTIO_CFG > $LOG_FILE 2>&1 &
VIRTIO_PID=$!
echo "hvisor virtio 已在后台启动 (PID: $VIRTIO_PID)，日志输出到 $LOG_FILE。"

echo "--- 第3步: 启动zone1 ---"
./hvisor zone start $ZONE1_CFG
echo "zone1 已启动。"

echo "--- 第4步: 等待并提取虚拟串口设备 ---"
echo "正在等待虚拟串口创建..."
while ! grep -q "char device" "$LOG_FILE"
do
  if ! ps -p $VIRTIO_PID > /dev/null; then
    echo "错误：hvisor virtio 进程 (PID: $VIRTIO_PID) 意外退出！请检查日志 $LOG_FILE"
    exit 1
  fi
  sleep 1
done

# =======================================================================
# ==                        *** 关键修改处 ***                         ==
# =======================================================================
# 从日志文件中捕获第一个包含"char device"的行
# 使用 "head -n 1" 来确保即使有多个匹配项，我们也只取第一个
DEVICE_LINE=$(cat $LOG_FILE | grep "char device" | head -n 1)
echo "已找到设备信息: $DEVICE_LINE"

# 使用awk从该行中提取最后一个字段（即设备路径）
DEVICE_PATH=$(echo "$DEVICE_LINE" | awk '{print $NF}')
echo "提取到的设备路径: $DEVICE_PATH"

if [ -z "$DEVICE_PATH" ]; then
    echo "错误：无法从日志中提取有效的设备路径！"
    exit 1
fi

echo "--- 第5步: 使用screen连接到虚拟串口 ---"
echo "正在尝试使用screen连接到 $DEVICE_PATH ..."
echo "要断开连接并保持会话在后台运行，请按 Ctrl+A 然后按 D"
echo "要重新连接，请使用命令: screen -r $SCREEN_SESSION_NAME"

# 检查设备文件是否存在
if [ ! -c "$DEVICE_PATH" ]; then
    echo "错误: 设备 $DEVICE_PATH 不存在或不是一个字符设备文件！"
    exit 1
fi

screen -S $SCREEN_SESSION_NAME $DEVICE_PATH

echo "已从screen会话中退出。"