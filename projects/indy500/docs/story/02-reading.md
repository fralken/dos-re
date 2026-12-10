# 2. Reading a 1989 program

## The problem
The game was written for the Intel 8086 family and MS-DOS: a processor that works on **16 bits at a time**, a program that sees its memory through registers called *segments*, no floating point, no libraries for 3D or physics, and, as far as we can tell, mostly assembly instead of compiled code.
A reader who knows Python or C has most of the ideas needed (variables, functions, loops) but the ground is different. This instalment lists what one has to know to read the other instalments, and what one has to distrust.

## The investigation
Reading assembly is slow in a specific way: each instruction does one small thing, and the meaning is in what a *dozen* of them do together. Four features of this machine account for most of the effort.

**1. A handful of registers and a flag register.** The processor has eight 16-bit registers for data and addresses (called AX, BX, CX, DX, SI, DI, BP, SP) and four *segment* registers (CS, DS, ES, SS). An instruction like `add ax, bx` adds two registers; the result also sets *flags* (zero, sign, carry, overflow) that the next instruction can test with a conditional jump.
There are no local variables with names: a value lives in a register until the routine needs the register for something else.

**2. Memory through segments.** An address is a **segment and an offset**, each 16 bits; the processor forms `segment × 16 + offset`. The program keeps code, global data and stack in different segments. One consequence is easy to miss: the same offset means different bytes in different segments, and the code says which only through *which register* it uses.
In this game, the points of the 3D scene live in the **stack segment** and are read through `SS`, while the display lists that refer to them are in the data segment. The Python rebuild keeps them as two separate arrays for the same reason (instalment 11).

**3. No calling convention.** In C, arguments go in a known place and the result comes back in a known place. Here every routine invents its own: this one takes a row in AX and a column in BX, that one returns its answer in the **carry flag** (*carry set means a hit*) and a second value in a register.
The rebuild gives each routine a normal Python signature, and the docstring says what the original takes and returns. But to find what a routine does one has to read how its callers prepare the registers and use the result.

**4. A program that writes its own surroundings.** The game loads drivers from its data files into memory and calls them through a table of far pointers (instalment 9); it patches a jump at start; it sets the timer to 60 interrupts a second and does its work **from the interrupt** (the step of the game is started by it, and so is the sound layer of instalment 9); it keeps the keyboard state in a table that an interrupt handler fills (instalment 4).
Reading it as a sequence of calls from `main` is wrong: half of the program is called by the hardware.

## The algorithm
![An angle as a word; fixed point](02-words.svg)

### Habits of the 8086 programmer, in the code
**Words wrap.** A 16-bit register holds 0 to 65535, and adding past the end starts again at 0. The game uses this on purpose. An **angle** is a word where 10000h (65536) is a full turn: add two angles and the result is right with no `mod 360` (panel A). To see a word as signed the rebuild calls `signed`.
`signed(0x7FFF + 1)` is -32768, as on the machine.

**No floating point: fixed point.** A number with a fraction is an integer with an implied scale. A multiplication of two words gives 32 bits; keeping the **high word** divides by 65536 (panel B). The table of cosines holds values up to 4000h, so `polar(1000, 0x2000)` (the vector of length 1000 at 45°) multiplies by the table value, shifts and keeps the high word: it gives (707, 707).
The scale of each quantity is a choice made by the original's programmer and is rarely written down: speed has one, angles another, loads another (in instalment 4, the constant 110 turned out to be exactly 1 g).

**Tables instead of functions.** `cos_sin` looks the cosine up in a table of 1,024 entries for the whole turn (one every 64 units of angle), and the sine is the same table read a quarter-turn away. `angle_of` is an arctangent table in steps of 1/2,048 of the ratio. `length`, the square root of x² + y², works **bit by bit** with a 16-bit remainder; the rebuild reproduces what it computes,
including that the original's remainder is not exact for very large vectors. The tables are in the game's data: the rebuild reads them from the user's own copy, it does not hold them.

**Signs by bit patterns.** To test the sign the code tests bit 15 (8000h). The usual idiom for the absolute value is three instructions (`cwd`, `xor`, `sub`) that make a mask of all ones for a negative number and use it to negate. It works for all words **except 8000h**, whose absolute value is itself, and the rebuild has `absolute` for this reason, a one-line function with a trap in it.

**Division is slow and can fail.** The processor divides a 32-bit number by a 16-bit one, and if the quotient does not fit in 16 bits it raises an **exception**. Some of the original's routines hit it in rare states, and the tests of the other instalments list "divide faults in both" among the outcomes: the rebuild must fail on the same states.

**The data segment is the state.** There are no objects. All state is a block of 64 KB, and a variable is an address in it: a four-wheel array is four words in a row, with the wheels always in the same order. This is why the rebuild's `Memory` is a plain image with `m[address]` for a word, and the named constants of a module are addresses. It looks primitive, and it is what lets a test compare the whole segment (instalment 1).

## The checks
How does one know that a reading is right? Not by reading it again: by a test. The misreadings found by comparison are the best illustration:
- the **carry lost** between two 16-bit additions of the work of a tyre (instalment 5): the code adds two words and ignores the carry, a bug of the original that the rebuild reproduces;
- the **empty tank** that is empty as soon as the high word of the fuel is zero (instalment 4);
- the **laps plus one**, which no test caught because the tests took the value from the state (instalment 6).
In each case the rebuild would be "more correct" than the original if it did the sensible thing. The task is to be *the same*.

What cannot be checked: **names** and **units**. `0x95CA` is called the track angle because it behaves like one; that is a reading, and the notes mark every such name as an interpretation.

## Take-aways
1. **Integers have a meaning only with their scale.** Find the scale of a value (a full turn, 1.0, one gravity) before the algorithm.
2. **Reproduce the machine, not the mathematics.** Wrap, truncation, the 8000h case, the lost carry: the original is what the 16-bit processor does with the programmer's intention.
3. **Routines have no signature.** Reading means reading the callers; the rebuild writes the signature the original never had, in the docstring.

**In the code:** `indy500/core/fixed_math.py` (`signed`, `cos_sin`, `polar`, `angle_of`, `length`), `indy500/core/memory.py` (`Memory`), `indy500/physics/tyre_forces.py` (`absolute`). **In the notes:** [overview.md](../overview.md); [glossary.md](glossary.md).
