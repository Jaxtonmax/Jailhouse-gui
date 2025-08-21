rm nohup2.out
# insmod ./hvisor.ko
# nohup ./hvisor virtio start ./zone2/zone2-linux-virtio.json > nohup2.out &
./hvisor zone start ./zone2/zone2-linux.json
# cat nohup2.out | grep "char device"
./hvisor zone list
