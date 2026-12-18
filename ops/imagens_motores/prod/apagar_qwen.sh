#!/bin/bash
# Aprovado pelo utilizador (12/12 12:05): apagar só o Qwen-Image-2512 do disco grande (/scratch).
du -sh /scratch/img_modelos/Qwen-Image-2512
rm -rf /scratch/img_modelos/Qwen-Image-2512
ls /scratch/img_modelos; df -h /scratch | tail -1
