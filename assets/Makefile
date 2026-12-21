.PHONY: default all clean

SIZES := 16 24 32 48 64 128 256
ICONS := $(foreach size,$(SIZES),icon-$(size).png)

default: all

all: $(ICONS)

$(TARGET): $(ICONS)
	magick convert $^ $@

icon-%.png: icon.svg
	inkscape -w $* -h $* -o $@ $^

clean:
	$(RM)
