rm nohup1.out
insmod ./hvisor.ko
nohup ./hvisor virtio start ./zone1rt/zone1-linux-virtio.json > nohup1.out &
./hvisor zone start /root/threevms/zone1rt/zone1-linux.json
cat nohup1.out | grep "char device"
./hvisor zone list
