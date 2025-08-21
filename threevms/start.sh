insmod hvisor.ko
mount -t proc proc /proc
mount -t sysfs sysfs /sys
rm nohup1.out
mkdir -p /dev/pts
mount -t devpts devpts /dev/pts
nohup ./hvisor virtio start ./zone1/zone1-linux-virtio.json > nohup1.out &
./hvisor zone start ./zone1/zone1-linux.json
cat nohup1.out | grep "char device" 
script /dev/null