/* Private attack object update for the two em049 channels, pillars and orbs.
   MH4G 1.2 0xb58c58, using GU's object layout, motion ID and actual step.
   Hit resolution and the hunter's own attack clock stay with GU. */
typedef unsigned char U;
typedef unsigned I;
#define num(p,i) (*(float*)((p)+(i)))
#define ptr(p,i) (*(U**)((p)+(i)))
#define id(p,i) (*(I*)((p)+(i)))

void update(U *b){
    U *owner=ptr(b,12);
    b[6]=255;
    if(!b[5])goto retire;
    if(owner && (b[0x31]&1)){
        I clip=((I(*)(U*))0x73a058)(owner);
        if(clip!=id(b,0x74)&&clip!=id(b,0x78)&&clip!=id(b,0x7c)&&clip!=id(b,0x80))goto retire;
    }
    U *sys=*(U**)0x2326764;
    if(!sys)return;
    float dt=num(sys,0x68);
    if(owner && (b[0x31]&2))dt*=num(owner,0x50c);
    if(num(b,0x5c)>0){
        float left=num(b,0x5c)-dt;
        num(b,0x5c)=left>0?left:0;
        if(left<=0)num(b,0x60)+=left;
        return;
    }
    // The update taking remaining time through zero still tests for contact.
    if(num(b,0x60)<=0)goto retire;
    num(b,0x60)-=dt;
    if(num(b,0x64)>0){
        float left=num(b,0x64)-dt;
        num(b,0x64)=left>0?left:0;
    }else if(num(b,0x68)>0){
        float left=num(b,0x68)-dt;
        num(b,0x68)=left>0?left:0;
    }
    return;
retire:
    b[5]=0;
    id(b,0)=0x193eb2c;
}
