bits 16
hdr:    dw 'MZ', (fend-hdr) % 512, (fend-hdr+511)/512, 0, 2, 16, 0xffff, 0, 0x200, 0, 0, 0, 0x1c, 0
        times 32-($-hdr) db 0
code:   push cs
        pop ds
        mov ax, 5
        push ax
        call square
        add sp, 2
        mov dx, msg-code
        mov ah, 9
        int 21h
        mov ax, 4c00h
        int 21h
square: push bp
        mov bp, sp
        mov ax, [bp+4]
        imul ax
        pop bp
        ret
msg:    db 'ciao$'
fend:
