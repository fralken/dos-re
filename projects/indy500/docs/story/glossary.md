# Glossary

| Word | Meaning |
|---|---|
| **word** | 16 bits. Values wrap around at 65536; the same bits read as signed go from -32768 to 32767. |
| **segment, offset** | the 8086 reaches memory through a segment register and a 16-bit offset: the physical address is `segment x 16 + offset`. Code is read through `CS`, data usually through `DS`, the stack through `SS`. A trailing `h` marks a hexadecimal number. |
| **`0000:2D01`** | our notation for code: the segment is counted **from where DOS loaded the program**, so `0000` is the first segment of the program, not the value of `CS`. In Spice86 the program is loaded at segment `017D`, so there `CS = 017D` and the routine is at `017D:2D01`. |
| **`DS:08D0`** | offset 08D0h in the program's data segment (`DS = 1600h` in Spice86, that is `1483h` counted from the load segment). |
| **routine** | a function of the original program. The story names the Python function that rebuilds it; its docstring gives the offset of the original. |
| **angle** | a word: a full turn is 10000h = 65536, so 4000h is a quarter turn. Adding angles wraps by itself. |
| **step** | one update of the simulation: 15 per second. |
| **along, lateral** | position on the track: distance round the lap, and distance across it from the inner side. |
| **plane position** | position seen from above, as `x`, `y`. |
| **oracle** | something that gives the right answer to compare with: here the original routine itself. |
| **Unicorn** | a CPU emulator used as a library: it runs one original routine on memory that we prepare. |
| **Spice86** | an emulator that runs the whole game and lets one stop it and read its memory. |
| **planted error** | a deliberate mistake in the rebuilt code, to see that the test notices it. |
| **verified / hypothesized** | compared with the original / read or observed, not (fully) compared. |
