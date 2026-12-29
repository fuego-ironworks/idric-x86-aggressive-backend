# Check the Android decoder object with a separate Linux entry point.
ARM_CLANG ?= clang
QEMU_A64 ?= qemu-aarch64

.PHONY: check
check: decode_picture.S check.S
	mkdir -p build
	"$(ARM_CLANG)" --target=aarch64-linux-android33 -ffixed-x18 -fPIC -c decode_picture.S -o build/decoder.o
	"$(ARM_CLANG)" --target=aarch64-linux-gnu -fuse-ld=lld -nostdlib -static \
	  -Wl,-e,_start,--image-base=0xfff00000,--section-start=.bss=0x100000000 \
	  check.S build/decoder.o -o build/check
	"$(QEMU_A64)" -cpu cortex-a53 build/check
