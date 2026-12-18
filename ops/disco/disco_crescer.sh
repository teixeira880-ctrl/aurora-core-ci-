#!/bin/bash
# Alarga a partição raiz da GPU depois do aumento do volume Block Storage na Scaleway (325 -> 825 GB).
# Sem reiniciar. Seguro: growpart e resize2fs/xfs_growfs funcionam com o sistema montado.
set -u
echo "== antes"; df -h /; lsblk
SRC=$(findmnt -no SOURCE /)            # ex.: /dev/sda1
FS=$(findmnt -no FSTYPE /)
DISK=/dev/$(lsblk -no PKNAME "$SRC")    # ex.: /dev/sda
PART=$(cat /sys/class/block/$(basename "$SRC")/partition)
echo "raiz=$SRC fs=$FS disco=$DISK particao=$PART"

# 1) o kernel vê o novo tamanho do disco (espera até 10 min)
for i in $(seq 1 60); do
  [ -w /sys/class/block/$(basename $DISK)/device/rescan ] && echo 1 > /sys/class/block/$(basename $DISK)/device/rescan
  G=$(( $(blockdev --getsize64 $DISK) / 1000000000 ))
  echo "disco=${G}GB"
  [ "$G" -ge 800 ] && break
  sleep 10
done
[ "$G" -ge 800 ] || { echo "FALHA: o disco ainda não mostra o novo tamanho"; exit 1; }

# 2) alargar a partição e o sistema de ficheiros
command -v growpart >/dev/null || apt-get install -y cloud-guest-utils
growpart "$DISK" "$PART" || echo "(growpart: talvez já alargada)"
case "$FS" in
  ext4|ext3) resize2fs "$SRC" ;;
  xfs) xfs_growfs / ;;
  *) echo "FALHA: sistema de ficheiros $FS não previsto"; exit 1 ;;
esac
echo "== depois"; df -h /

# 3) regressão obrigatória
if [ -x /root/reg_check4.sh ]; then
  R=$(bash /root/reg_check4.sh 2>&1 | tail -3); echo "$R"
fi
echo FIM
