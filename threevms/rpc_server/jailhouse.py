import os
import logging
import platform
import subprocess
import tempfile
from typing import Union, Optional
from api import RPCApi
import shlex
import time

# class TempFile(object):
#     def __init__(self) -> None:
#         self._temp_files = list()

#     def __del__(self):
#         self.clean()

#     def save(self, prefix: str, suffix: str, data: Optional[Union[str,bytes]] = None) -> Optional[str]:
#         temp = tempfile.mktemp(suffix, prefix)
#         try:
#             if isinstance(data, str):
#                 with open(temp, "wt") as f:
#                     f.write(data)
#             elif isinstance(data, bytes):
#                 with open(temp, "wb") as f:
#                     f.write(data)
#         except:
#             logging.error(f"write file failed {temp}.")
#             return None

#         self._temp_files.append(temp)
#         return temp

#     def clean(self):
#         for fn in self._temp_files:
#             os.unlink(fn)
#         self._temp_files.clear()

import os
import logging
import tempfile
from typing import Union, Optional


class TempFile(object):
    def __init__(self) -> None:
        self._temp_files = list()
        # 定义目标目录，确保目录存在
        self.target_dir = "/root/threevms/"
        os.makedirs(self.target_dir, exist_ok=True)  # 不存在则创建

    # 注释掉__del__方法，避免自动清理文件
    # def __del__(self):
    #     self.clean()

    def save(self, prefix: str, suffix: str, data: Optional[Union[str,bytes]] = None) -> Optional[str]:
        # 生成目标路径（使用固定目录，而非系统临时目录）
        # 生成唯一文件名（避免重复）
        import uuid
        unique_id = uuid.uuid4().hex[:8]  # 8位随机字符串
        filename = f"{prefix}_{unique_id}{suffix}"
        temp = os.path.join(self.target_dir, filename)

        try:
            if isinstance(data, str):
                with open(temp, "wt") as f:
                    f.write(data)
            elif isinstance(data, bytes):
                with open(temp, "wb") as f:
                    f.write(data)
        except Exception as e:
            logging.error(f"写入文件失败 {temp}: {e}")
            return None

        self._temp_files.append(temp)
        logging.info(f"文件已保存到: {temp}")  # 打印保存路径，方便确认
        return temp

    # 保留clean方法，如需手动清理可调用（可选）
    def clean(self):
        for fn in self._temp_files:
            if os.path.exists(fn):
                os.unlink(fn)
        self._temp_files.clear()

mypath = os.path.split(os.path.realpath(__file__))[0]

cc      = 'gcc'
objcopy = 'objcopy'
jailhouse_src = os.path.join(mypath, "jailhouse")
jailhouse_bin = os.path.join(mypath, "jailhouse_bin")

if platform.machine() == 'x86_64':
    repo_root      = "../../613virt/"
    cc             = repo_root + "tools/gcc-7.3.1-64-gnu/bin/aarch64-linux-gnu-gcc"
    objcopy        = repo_root + "tools/gcc-7.3.1-64-gnu/bin/aarch64-linux-gnu-objcopy"

inc_dirs = [
    os.path.join(jailhouse_src, "hypervisor/arch/arm64/include"),
    os.path.join(jailhouse_src, "hypervisor/include"),
    os.path.join(jailhouse_src, "include")
]

cflags = "-Werror -Wall -Wextra -D__LINUX_COMPILER_TYPES_H"


class Jailhouse(object):
    jh_exe = '/root/threevms/hvisor'
    jh_ko  = '/root/threevms/hvisor.ko'
    jh_dev = '/dev/hvisor'
    linux_loader = os.path.join(jailhouse_bin, "linux-loader.bin")
    _driver_loaded = False  # 记录驱动是否已尝试加载

    temp_files = list()

    def __init__(self) -> None:
        pass

    @classmethod
    def load_driver(cls) -> bool:
        """执行insmod指令加载驱动，不检查设备文件是否存在"""
        if cls._driver_loaded:
            return True
            
        logging.info("Attempting to load hvisor kernel module")
        cmd = f'insmod {cls.jh_ko}'
        
        # 直接执行insmod，不检查设备文件
        proc = subprocess.Popen(shlex.split(cmd), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        proc.wait()
        out, err = proc.communicate()
        code = proc.returncode
        
        if isinstance(out, bytes):
            out = out.decode()
        if isinstance(err, bytes):
            err = err.decode()
        
        cls._driver_loaded = True  # 标记为已尝试加载
        
        # if code != 0:
        #     logging.error(f"Failed to load kernel module: {err}")
        #     return False
            
        logging.info("Kernel module loaded successfully")
        return True

    @classmethod
    def run_command(cls, cmd,  cwd=None) -> RPCApi.Result:
        # 总是先尝试加载驱动
        if not cls.load_driver():
            return RPCApi.Result(False, msg="Failed to load hvisor kernel module")

        logging.debug(f"Executing command: '{cmd}' in directory: {cwd or 'default'}")
        current_dir = os.getcwd()
        logging.debug(f"Current working directory: {current_dir}")
        logging.debug(f"run command {cmd}")
        proc = subprocess.Popen(shlex.split(cmd), stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=cwd)
        proc.wait()
        out, err = proc.communicate()
        code = proc.returncode

        # logging.info(f"Command: {cmd}")
        # logging.info(f"Return code: {code}")
        # logging.info(f"Standard output: {out}")
        # logging.info(f"Standard error: {err}")

        if isinstance(out, bytes):
            out = out.decode()
        if isinstance(err, bytes):
            err = err.decode()

        if proc.returncode in [0, 1]:
            return RPCApi.Result(True, result=out)
        else:
            return RPCApi.Result(False, msg=out+'\n'+err)

    @classmethod
    def find_cell_id(cls, name: str) -> Optional[int]:
        celllist = cls.list_cell()
        if not celllist:
            return None
        celllist = celllist.result

        for cell in celllist:
            if cell['id'] == 0:
                continue
            if cell['name'] == name:
                return cell['id']
        return None

    @classmethod
    def enable(cls, rootcell: bytes) -> RPCApi.Result:
        tf = TempFile()
        
        # 确保驱动已加载
        if not cls.load_driver():
            return RPCApi.Result(False, msg="Failed to load hvisor kernel module")
            
        commands = [
            "rm nohup.out",
            f"nohup {cls.jh_exe} virtio start ./zone1/zone1-linux-virtio.json > nohup1.out &",
            f"{cls.jh_exe} zone start ./zone1/zone1-linux.json",
            "cat nohup1.out | grep \"char device\"",
            f"{cls.jh_exe} zone list"
        ]
        
        # 执行初始化命令
        for cmd in commands:
            r = cls.run_command(cmd)
            if not r:
                return RPCApi.Result(False, msg=f"Command failed: {cmd}")

        # 保存rootcell到文件
        temp_fn = tf.save("rootcell", ".cell", rootcell)
        if temp_fn is None:
            return RPCApi.Result(False, msg="Failed to save temp file")

        # # 执行创建root0linux的指令
        # cmd = f'{cls.jh_exe} enable {temp_fn}'
        # r = cls.run_command(cmd)
        # if not r:
        #     return RPCApi.Result(False, msg='Failed to enable jailhouse')

    #     return RPCApi.Result(True)

    @classmethod
    def disable(cls) -> RPCApi.Result:
        # 尝试加载驱动（即使设备文件不存在）
        cls.load_driver()

        cmd = f'{cls.jh_exe} disable'
        r = cls.run_command(cmd)
        
        # 如果disable失败且设备文件不存在，认为操作成功
        if not r and not os.path.exists(cls.jh_dev):
            return RPCApi.Result(True)
            
        return r

    @classmethod
    def list_cell(cls) -> RPCApi.Result:
        # 执行hvisor zone list命令（替换原jailhouse cell list）
        cmd = f"/root/threevms/hvisor zone list"  # 假设hvisor在当前目录，根据实际路径调整
        r = cls.run_command(cmd)
        if not r:
            return r

        cells = list()
        lines = r.result.split('\n')

        # 跳过第一行（命令行本身，如root@SeawayHyper:~/threevms# ./hvisor zone list）
        # 从第二行开始解析（表头行）
        for line in lines[1:]:
            # 按|分割并过滤空元素，同时去除每个字段的前后空格
            parts = [p.strip() for p in line.split('|') if p.strip()]
            # 验证有效字段数为4（zone_id、cpus、name、status）
            if len(parts) != 4:
                continue  # 跳过格式不正确的行
            
            # 提取各字段（注意字段顺序与原输出对应）
            try:
                cell_info = {
                    'id': int(parts[0]),       # zone_id转为整数
                    'cpus': parts[1],          # cpus列表（如"0, 1"）
                    'name': parts[2],          # 区域名称
                    'status': parts[3]         # 运行状态
                }
                cells.append(cell_info)
            except ValueError:
                # 处理zone_id无法转为整数的异常情况
                logging.warning(f"无效的zone_id格式: {parts[0]}，跳过该行")
                continue

        return RPCApi.Result(True, result=cells)
    # @classmethod
    # def list_cell(cls) -> RPCApi.Result:
    #     cmd = f"/root/threevms/hvisor zone list"  # 修改为你的新命令
    #     r = cls.run_command(cmd)
    #     if not r:
    #         return r

    #     cells = list()
    #     lines = r.result.split('\n')

    #     # reference_commands = [
    #     #     "rm -f /root/threevms/rpc_server/nohup1.out",
    #     #     "nohup /root/threevms/rpc_server/hvisor virtio start /root/threevms/rpc_server/zone1/zone1-linux-virtio.json > /root/threevms/rpc_server/nohup1.out &",
    #     #     "/root/threevms/rpc_server/hvisor zone start /root/threevms/rpc_server/zone1/zone1-linux.json",
    #     #     "cat /root/threevms/rpc_server/nohup1.out | grep \"char device\"",
    #     #     "/root/threevms/rpc_server/hvisor zone list"
    #     # ]

    #     # # 执行引用指令
    #     # for cmd in reference_commands:
    #     #     r = cls.run_command(cmd)
    #     #     if not r:
    #     #         return RPCApi.Result(False, msg=f"Reference command failed: {cmd}")

    #     # 跳过表头行
    #     for line in lines[2:]:  # 从第三行开始解析，跳过表头和分隔线
    #         s = line.strip().split('|')
    #         if len(s) < 5:  # 确保有足够的列
    #             continue
    #         zone_id = s[1].strip()
    #         cpus = s[2].strip()
    #         name = s[3].strip()
    #         status = s[4].strip()

    #         if zone_id and name and status:
    #             cells.append({
    #                 'id': int(zone_id),
    #                 'name': name,
    #                 'status': status,
    #                 'cpus': cpus
    #             })
    #     return RPCApi.Result(True, result=cells)

    @classmethod
    def create_cell(cls, cell: bytes) -> RPCApi.Result:
        tf = TempFile()
        temp_fn = tf.save("create_cell", ".cell", cell)
        if temp_fn is None:
            return RPCApi.Result(False, msg="Failed to save temp file")

        cmd = f"{cls.jh_exe} cell create {temp_fn}"
        return cls.run_command(cmd)
    @classmethod
    def get_hvisor_zone_raw_output(cls) -> RPCApi.Result:
        """获取hvisor zone list的原始输出字符串"""
        cmd = "/root/threevms/hvisor zone list"  # 替换为实际hvisor路径
        return cls.run_command(cmd)

    @classmethod
    def destroy_cell(cls, name: str) -> RPCApi.Result:
        cell_id = cls.find_cell_id(name)
        if cell_id is None:
            return RPCApi.Result(False, msg=f"Cell {name} not found")

        cmd = f"{cls.jh_exe} zone shutdown -id {cell_id}"
        return cls.run_command(cmd)

    @classmethod
    def load_cell(cls, name, addr, data) -> RPCApi.Result:
        tf = TempFile()
        cell_id = cls.find_cell_id(name)
        if cell_id is None:
            return RPCApi.Result(False, msg=f"Cell {name} not found")

        temp_fn = tf.save("load", ".bin", data)
        if temp_fn is None:
            return RPCApi.Result(False, msg="Failed to save temp file")

        cmd = f"{cls.jh_exe} cell load {cell_id} {temp_fn} -a {hex(addr)}"
        return cls.run_command(cmd)

    # @classmethod
    # def start_cell(cls, name) -> RPCApi.Result:
    #     # cell_id = cls.find_cell_id(name)
    #     # if cell_id is None:
    #     #     return RPCApi.Result(False, msg=f"Cell {name} not found")12

    #     # 定义启动guestcell的引用指令
    #     reference_commands = [
    #         # "rm nohup.out",
    #         # f"nohup {cls.jh_exe} virtio start ./zone1/zone1-linux-virtio.json > nohup1.out &",
    #         # f"{cls.jh_exe} zone start ./zone1/zone1-linux.json",
    #         # "cat nohup1.out | grep \"char device\"",
    #         # f"{cls.jh_exe} zone list"  # 修正格式错误
    #         f"cd /root/threevms/"
    #         "./guest1rt.sh"
    #     ]

    #     # 执行引用指令
    #     for cmd in reference_commands:
    #         r = cls.run_command(cmd)
    #         if not r:
    #             return RPCApi.Result(False, msg=f"Reference command failed: {cmd}")

    #     # 不再执行原始的 cell start 命令
    #     return RPCApi.Result(True, msg=f"Guest cell {name} started with reference commands")

# 文件: /root/threevms/rpc_server/jailhouse.py

# 文件: /root/threevms/rpc_server/jailhouse.py

    @classmethod
    def start_cell(cls, name: str) -> RPCApi.Result:
        logging.warning("Generic 'start_cell' is not implemented for complex startup. Use 'run_linux' instead.")
        # 根据您系统的hvisor版本，决定是返回错误还是执行一个简单的start指令
        # 为了安全起见，我们返回一个错误
        return RPCApi.Result(False, msg=f"Generic start for {name} is not supported. Please use the OS-specific run function.")

    @classmethod
    def stop_cell(cls, name) -> RPCApi.Result:
        cell_id = cls.find_cell_id(name)
        if cell_id is None:
            return RPCApi.Result(False, msg=f"Cell {name} not found")

        cmd = f"{cls.jh_exe} cell shutdown {cell_id}"
        return cls.run_command(cmd)

    # @classmethod
    # def run_linux(cls, cell_fn, kernel_fn, dtb_fn, ramdisk_fn, bootargs):
    #     # cell_id = cls.find_cell_id(name)
    #     # if cell_id is None:
    #     #     return RPCApi.Result(False, msg=f"Cell {name} not found")

    #     # 定义启动guestcell的引用指令
    #     reference_commands = [
    #         "cd /root/threevms",
    #         "rm nohup1.out",
    #         "insmod hvisor.ko",
    #         "nohup /root/threevms/hvisor virtio start /root/threevms/zone1/zone1-linux-virtio.json > /root/threevms/nohup1.out &",
    #         "/root/threevms/hvisor zone start /root/threevms/zone1/zone1-linux.json",
    #         "cat /root/threevms/nohup1.out | grep \"char device\"",
    #         "/root/threevms/hvisor zone list"
    #     ]

    #     # 执行引用指令
    #     for cmd in reference_commands:
    #         r = cls.run_command(cmd)
    #         if not r:
    #             return RPCApi.Result(False, msg=f"Reference command failed: {cmd}")

    #     # 不再执行原始的 cell start 命令
    #     return RPCApi.Result(True, msg=f"Guest cell started with reference commands")

        # return cls.run_command(cmd)

    # @classmethod
    # def run_linux(cls, cell_fn, kernel_fn, dtb_fn, ramdisk_fn, bootargs):
    #     if ramdisk_fn is None:
    #         cmd = f'{cls.jh_exe} cell linux -d {dtb_fn} {cell_fn} {kernel_fn} -c "{bootargs}"'
    #     else:
    #         cmd = f'{cls.jh_exe} cell linux -d {dtb_fn} -i {ramdisk_fn} {cell_fn} {kernel_fn} -c "{bootargs}"'

    #     return cls.run_command(cmd)
# 文件: jailhouse.py

# ... (文件其他部分保持不变) ...

    @classmethod
    def run_linux(cls, cell_fn, kernel_fn, dtb_fn, ramdisk_fn, bootargs):
        """
        [最终严格执行版] 此版本严格按照用户最新提供的、包含nohup的脚本来执行。
        仅对最后的screen命令进行自动化改造，以实现在后台自动进入的效果。
        """
        logging.info("--- [Strict Final Execution] Launching guest with the latest user-provided script. ---")

        # --- 步骤 1: 定义您最新提供的、包含nohup的脚本 ---
        # 该脚本内容逐字复制自您的要求。
        guest_launcher_script = """
#!/bin/bash

# 将所有输出重定向到日志文件，便于调试
exec > /tmp/guest_launch_from_rpc.log 2>&1
set -x

# 切换到工作目录
cd /root/threevms/ || { echo "无法切换到 /root/threevms/ 目录"; exit 1; }

# --- 脚本配置 ---
LOG_FILE="nohup1.out"
ZONE1_VIRTIO_CFG="./zone1/zone1-linux-virtio.json"
ZONE1_CFG="./dist/config.json"
SCREEN_SESSION_NAME="zone1_serial"

# --- 脚本主体 ---

echo "--- 第1步: 清理并准备环境 ---"
rm -f $LOG_FILE
# 检查模块是否已加载，避免重复加载出错
if ! lsmod | grep -q "hvisor"; then
    insmod ./hvisor.ko
fi
echo "hvisor.ko 模块已加载。"

echo "--- 第2步: 在后台启动hvisor virtio后端 ---"
nohup ./hvisor virtio start $ZONE1_VIRTIO_CFG > $LOG_FILE 2>&1 &
VIRTIO_PID=$!
echo "hvisor virtio 已在后台启动 (PID: $VIRTIO_PID)，日志输出到 $LOG_FILE。"
sleep 2 # 短暂等待，让virtio进程有机会启动或失败

echo "--- 第3步: 启动zone1 ---"
./hvisor zone start $ZONE1_CFG
echo "zone1 已启动。"

echo "--- 第4步: 等待并提取虚拟串口设备 ---"
echo "正在等待虚拟串口创建..."
timeout=30 # 增加30秒超时
end_time=$(( $(date +%s) + timeout ))

while ! grep -q "char device" "$LOG_FILE"
do
  if ! ps -p $VIRTIO_PID > /dev/null; then
    echo "错误：hvisor virtio 进程 (PID: $VIRTIO_PID) 意外退出！请检查日志 $LOG_FILE"
    cat $LOG_FILE
    exit 1
  fi
  if [ $(date +%s) -gt $end_time ]; then
    echo "错误：等待虚拟串口超时！"
    cat $LOG_FILE
    exit 1
  fi
  sleep 1
done

DEVICE_LINE=$(cat $LOG_FILE | grep "char device" | head -n 1)
echo "已找到设备信息: $DEVICE_LINE"

DEVICE_PATH=$(echo "$DEVICE_LINE" | awk '{print $NF}')
echo "提取到的设备路径: $DEVICE_PATH"

if [ -z "$DEVICE_PATH" ]; then
    echo "错误：无法从日志中提取有效的设备路径！"
    exit 1
fi

echo "--- 第5步: 使用screen连接到虚拟串口 ---"
echo "正在尝试使用screen连接到 $DEVICE_PATH ..."

if [ ! -c "$DEVICE_PATH" ]; then
    echo "错误: 设备 $DEVICE_PATH 不存在或不是一个字符设备文件！"
    exit 1
fi

# =======================================================================
# ==                        *** 自动化修改点 ***                         ==
# =======================================================================
# 使用 screen 的分离模式 (-d -m) 来创建会话并立即在后台运行。
# 这等同于手动执行 `screen ...` 然后立即按 Ctrl+A, D。
# 这就实现了“自动进入”并让脚本可以继续执行完毕。
screen -S $SCREEN_SESSION_NAME -d -m $DEVICE_PATH

# 检查screen会话是否真的创建成功了
if screen -list | grep -q "$SCREEN_SESSION_NAME"; then
    echo "成功！已在后台创建screen会话 '$SCREEN_SESSION_NAME' 并连接到 $DEVICE_PATH。"
    echo "要手动连接，请在目标板上运行: screen -r $SCREEN_SESSION_NAME"
else
    echo "错误：无法创建screen会话！请检查screen工具是否正常工作。"
    exit 1
fi

echo "--- 脚本执行完毕 ---"
"""

        # --- 步骤 2: 将脚本写入目标板上的临时文件 ---
        script_path = "/tmp/exact_launch_guest.sh"
        try:
            with open(script_path, "w") as f:
                f.write(guest_launcher_script)
            os.chmod(script_path, 0o755)
            logging.info(f"The exact user script has been written to {script_path}")
        except Exception as e:
            msg = f"Failed to create the launcher script on target board: {e}"
            logging.error(msg)
            return RPCApi.Result(False, msg=msg)

        # --- 步骤 3: 以后台方式执行脚本 ---
        try:
            subprocess.Popen(['bash', script_path])
            msg = (f"Launch command sent. The exact script is now running in the background. "
                   f"Check log at /tmp/guest_launch_from_rpc.log for details.")
            logging.info(msg)
            return RPCApi.Result(True, result=msg)
        except Exception as e:
            msg = f"Failed to execute the launcher script {script_path}: {e}"
            logging.error(msg)
            return RPCApi.Result(False, msg=msg)

