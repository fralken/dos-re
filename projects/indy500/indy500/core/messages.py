"""The messages of the events in the status bar (4F52: the game records an event; `render3d/status_bar.messages`, 4F84, shows them).

Each event is an offset in steps of 4 (the number that the rebuilt routines return as `("event", n)`) into a table of two words, a timer and a text of
the commands of 5FDE: 0 PAUSED, 04h CRUISE OFF, 08h CRUISE ON, 0Ch SOUND ON, 10h SOUND OFF, 14h SOUND LOW, 18h YOU WON!, 1Ch NO FUEL, 20h ENG BLEW,
24h TIRE BLEW, 28h PRESS ESC. The timer counts the ticks of the game's timer (`9865`, 60 a second)."""

TABLE = 0x1650                       # for each event: the timer, then the text (+2)
TEXT = 2
URGENT_FIRST, URGENT_END = 0x04, 0x18          # the messages of the keys, shown before the pause and the others; a new one clears them all
OTHERS_END = 0x2C                    # 18h to 28h: the messages of the race and of the car
CURRENT = 0x167C                     # the event shown now (0: none)
LAST_TICKS = 0x167E                  # the ticks when the timer was last counted down
BLANKS = 0x1680                      # how many times the blank text is still to be printed (over the two pages)
BLANK_TEXT, PAUSED_TEXT = 0x1688, 0x1696           # PAUSED blinks: 501D compares the text with this address
PAUSED_EVENT = 0
TICKS = 0x9865                       # the tick counter of the game's timer interrupt (1196)
MENU_STATE = 0x986D                  # byte: bit 0 the game is paused, bit 3 the pause has just ended (3811)
PAUSED, PAUSE_ENDED = 0x01, 0x08
WHEEL_STATE = 0x96FE                 # the word that turns the colours of the tyres (physics/motion.FOURTH_WHEEL_STATE): cleared by a pause
SHORT, LONG, PRESS_ESC_TIME = 180, 300, 3600     # the ticks a message lasts: the urgent ones, the others, PRESS ESC


def post(m, event):
    """4F52-4F83: an event starts its message; it clears the urgent ones."""
    for other in range(URGENT_FIRST, URGENT_END, 4):
        m[TABLE + other] = 0
    m[TABLE + event] = PRESS_ESC_TIME if event == 0x28 else LONG if event >= URGENT_END else SHORT


def text(m, event):
    """The words of the message of an event (after the commands that place and colour it), as a string."""
    address = m[TABLE + event + TEXT]
    letters = []
    while m.data[address]:
        code = m.data[address]
        if code == 1:                                # move: row and column follow
            address += 3
        elif code < 0x0D:                            # a colour: the byte after is the colour
            address += 2
        else:
            letters.append(chr(code))
            address += 1
    return "".join(letters).strip()


def pause(m):
    """3811-383A without the sound (C5B2 stops the cars' sounds at a pause, C540 starts them again): the pause key; bit 0 of `986D` turns,
    and when the pause ends bit 3 tells the messages to blank the place of PAUSED (4F84). Return True if the game is now paused."""
    post(m, PAUSED_EVENT)
    m.data[MENU_STATE] ^= PAUSED
    if m.data[MENU_STATE] & PAUSED:
        m[WHEEL_STATE] = 0
        return True
    m.data[MENU_STATE] = (m.data[MENU_STATE] & ~PAUSED | PAUSE_ENDED) & 0xFF
    return False
