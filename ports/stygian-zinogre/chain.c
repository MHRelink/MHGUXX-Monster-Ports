/* 4G 1.2 group 7. GU 1.4 guest ABI, actor-relative offsets. */
typedef unsigned char U;
typedef unsigned I;
#define play ((void(*)(U*,I,float,float))0x2aff40)
#define hit ((void(*)(U*,I,I,I))0x27dc2c)
#define crossed ((int(*)(U*,float))0x2b0a30)
#define window ((int(*)(U*,I,float*,float,float))0x2b0a24)
// 4G 900014 selects the action profile. 904c1c separately clears
// both movement vectors. Clearing velocity alone leaves the old profile.
#define profile_default(a) ((void(*)(U*,I))0x2bc8b0)(a,0)
#define reset_motion ((void(*)(U*))0x27bdd4)
#define end ((int(*)(U*))0x2b0a84)
#define charge ((int(*)(U*))0x281790)
#define next ((void(*)(U*,I,I,I,I))0x276154)
#define speed ((void(*)(U*,float))0x2b0870)
#define rotate ((void(*)(U*,int,float,float))0x276e8c)
#define aim ((void(*)(U*,I,I))0x276cc4)
#define reach ((void(*)(U*,I,float,float,float,float,float,float,float))0x10fa7e0)
#define atan_game ((float(*)(float,float))0x15efd70)
#define scalar(p,k) (*(float*)((p)+(k)))
#define word(p,k) (*(I*)((p)+(k)))
static inline I bearing(U*s){
 float x=scalar(s,0x1d0)-scalar(s,64), z=scalar(s,0x1d8)-scalar(s,72);
 return (unsigned short)(int)(atan_game(x,z)*10430.378f+0.5f);
}
static inline float distance_to_target(U*s){
 float x=scalar(s,0x1d0)-scalar(s,64), z=scalar(s,0x1d8)-scalar(s,72);
 return ((float(*)(float))0x15efddc)(x*x+z*z);
}
static inline int clamp(int delta,int limit){
 return delta>limit?limit:delta< -limit?-limit:delta;
}
static inline void track(U*a,U*s,float rate){
 aim(a,(I)(0.5f+rate*182.04444f*scalar(s,0x398)),0);
}
static inline void track_window(U*a,U*s,float lo,float hi,float rate,int scaled){
 float fraction=0;
 if(window(a,9,&fraction,lo,hi)){
  if(scaled)track(a,s,rate*fraction);
  else aim(a,(I)(0.5f+182.04444f*rate*fraction),0);
 }
}
static inline void done(U*a){(*(void(**)(U*))(*(I*)a+0x3dc))(a);}
static inline void claw(U*a,I side){hit(a,0,charge(a)?(side?55:56):(side?4:7),0);}
static inline __attribute__((always_inline)) void follow(U*a,I side,I mode,I var){
 if(mode && mode<=2 && var<4)next(a,7,(mode==1?160:168)+(side?0:4)+var,1,0);
 else done(a);
}
// MH4G 0x833464. This retreat uses the initial bearing, not the
// continuously reacquired direction and reach curve of slots 8/9.
static inline void retreat(U*a,U*s,U*w,I side,U*phase){
 if(!*phase){
  *phase=1;reset_motion(a);play(a,side?518:519,0,0);
  word(w,0x18)=bearing(s);
  float dist=distance_to_target(s);
  scalar(w,0x20)=dist<350?350-dist:0;
 }else if(*phase==1){
  if(window(a,3,0,4,20)){
   aim(a,3868,0);
   float theta=(float)(word(w,0x18)&65535)*0.00009587379924f;
   float sn=((float(*)(float))0x15efde8)(theta);
   float cs=((float(*)(float))0x15efdf4)(theta);
   float dt=((float(*)(U*))0x2becf0)(a)*scalar(a,0x1c);
   float dx=side?13.4187f:-13.4187f;
   float dz=(-302-scalar(w,0x20))*0.0625f;
   scalar(s,64)+=(dx*cs+dz*sn)*dt;
   scalar(s,72)+=(dz*cs-dx*sn)*dt;
  }
  if(end(a)==1){*phase=2;play(a,side?513:514,2,18);claw(a,side);}
 }else{
  float fraction=0;
  if(window(a,9,&fraction,0,10))track(a,s,2*fraction);
  if(end(a)==1)done(a);
 }
}
void step(U*a,const U*p){
 U*s=*(U**)(a+0x1428), *phase=s+0x1a1,*w=*(U**)(a+0x1428+0xb698);
 I side=p[0],mode=p[1],var=p[2],slot=p[3],st=*phase;

 if(slot==42){
  if(!st){
   *phase=1;s[0x1a2]=0;play(a,537,2,0);
   ((void(*)(U*,I,I,float))0x278b88)(a,0,0,-500);
  }else if(st==1){
   if(!s[0x1a2] && crossed(a,68)){s[0x1a2]=1;hit(a,0,charge(a)?60:11,3);}
   int finished=end(a)==1, reached=((int(*)(U*,I,I))0x278c34)(a,0,0);
   if(finished){
    if(reached){*phase=2;play(a,21,4,66);}
    else play(a,537,0,114);
   }
  }else if(end(a)==1)done(a);
  return;
 }
 if(!w){done(a);return;}
 if(slot==10||slot==11){retreat(a,s,w,side,phase);return;}
 if(slot==99){
  if(!st){
   *phase=1;profile_default(a);play(a,541,2,0);hit(a,0,17,0);speed(a,charge(a)?1.15f:1);
   word(w,0x14)=(unsigned short)(bearing(s)-word(s,0x54))>=32768;
  }else if(st==1){
   if(window(a,3,0,10,30))track(a,s,3.5f);
   // MH4G 837d74: cache the first bearing and range before the pivot.
   if(crossed(a,30)){
    scalar(w,0x20)=distance_to_target(s);word(w,0x18)=bearing(s);
   }
   if(crossed(a,150))*phase=2;
   else if(end(a)==1)done(a);
  }else if(st==2){
    *phase=3;profile_default(a);play(a,542,2,6);speed(a,0.9f);hit(a,0,24,0);
    scalar(w,0x20)=distance_to_target(s);
  }else{
   if(crossed(a,40))speed(a,0.95f);
   word(w,0x18)=bearing(s);
   I away=(word(w,0x18)+32768)&65535;
   reach(a,away,0,30,scalar(w,0x20),0,800,800,0);
   int rate=window(a,3,0,0,40)?8:window(a,3,0,40,60)?3:0;
   if(rate){
    int limit=(int)(0.5f+rate*182.04444f*scalar(s,0x398));
    I h=word(s,0x54);word(s,0x54)=(h+clamp((short)(away-h),limit))&65535;
   }
   if(crossed(a,144)){*phase=4;next(a,7,word(w,0x14)?4:5,1,0);}
   else if(end(a)==1)done(a);
  }
  return;
 }
 if(slot>=178){
  if(st==3){if(a[0x7420])next(a,7,182+side,1,0);return;}
  if(st==1 && slot<182)track_window(a,s,0,44,2,0);
  if(st==1 && slot>=182)track_window(a,s,36,56,3,0);
  if(!st){I hand=slot<182?!side:side;*phase=1;play(a,hand?513:514,0,24);claw(a,hand);}
  else if(st==1 && mode==2 && crossed(a,102)){*phase=2;play(a,side?553:552,0,0);}
  else if(end(a)==1){if(st==2){*phase=3;if(a[0x7420])next(a,7,182+side,1,0);}else done(a);}
  return;
 }
 if(!st){
  // 0x832458 chooses the aerial branch before the windup.
  I q=*(I*)0x1a8ad90;
  I aerial=q && ((int(*)(I))0x5a8d68)(q)>=5 &&
       *(unsigned short*)(a+0x73e8)%100>=50;
  s[0x1a2]=aerial;
  if(aerial){w[0x115]=side;w[0x116]=mode;w[0x117]=var;}
  *phase=1;profile_default(a);play(a,side?518:519,0,0);
  if(!aerial)speed(a,charge(a)?1.25f:1);
  reset_motion(a);
  scalar(w,0x20)=distance_to_target(s);return;
 }
 if(st==4)track_window(a,s,26,46,1,1);
 if(st==1){
  track_window(a,s,4,20,4.125f,1);
  word(w,0x18)=bearing(s);
  reach(a,word(w,0x18),0,24,scalar(w,0x20),0,800,-800,0);
 }else if(st==2){
  rotate(a,(int)word(w,0x1c),0,20);
  reach(a,word(w,0x18),24,36,scalar(w,0x20),0,1000,-400,350);
 }else if(st==3)rotate(a,(int)word(w,0x1c),10,22);
 if(st==1 && end(a)==1){
  if(s[0x1a2]){
   s[0x1a2]=0;
   scalar(w,0x2c)=0;
   *phase=4;profile_default(a);play(a,side?570:571,0,18);
   word(w,0x18)=bearing(s);
   word(w,0x1c)=clamp((short)(word(w,0x18)-word(s,0x54)),5461);
   scalar(w,0x20)=distance_to_target(s);
   ((void(*)(U*,I,float,float,float,float))0x10fc550)(a,0,-300,0,500,12);
  }else{*phase=2;play(a,side?513:514,2,18);claw(a,side);
   speed(a,charge(a)?1.2f:1);
   word(w,0x18)=bearing(s);
   word(w,0x1c)=clamp((short)(word(w,0x18)-word(s,0x54)),5461);
   scalar(w,0x20)=distance_to_target(s);
  }
 }else if(st==2 && mode && crossed(a,102)){*phase=3;play(a,side?552:553,0,0);
  word(w,0x1c)=clamp((short)(bearing(s)-word(s,0x54)),16384);
 }
 else if(st>1 && end(a)==1){
  *phase=5;
  if(st==4 || st==5){
   if(a[0x7420])next(a,7,219,1,0);
   else play(a,side?574:575,0,0);
  }
  else if(st==3)follow(a,side,mode,var);
  else done(a);
 }
}
