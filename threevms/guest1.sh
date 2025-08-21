rm nohup1.out
insmod ./hvisor.ko
nohup ./hvisor virtio start ./zone1/zone1-linux-virtio.json > nohup1.out &
./hvisor zone start ./zone1/zone1-linux.json
cat nohup1.out | grep "char device"
./hvisor zone list

