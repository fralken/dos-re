org 100h
start:  mov dx, msg
        mov ah, 9
        int 21h
        jmp start
msg:    db 'ciao$'
