// Static tables are generated from this installation's source. Only a
// program counter, return stack and small per-monster registers are mutable.
typedef struct {
    unsigned cat,number,overwrite,variant,filter,begin,finish,cost;
    float stop,seconds,radius,angle,forward,offset,minimum,maximum,turn_max,turn_min,target_distance,vision,jump_range,jump_frames;
} ActionSpec;
typedef struct { unsigned short code,x,y; } Instruction;
typedef struct { unsigned short code,inv,to; unsigned x,y; } Condition;
typedef struct { unsigned short key,weight,exclude[4]; } Option;
typedef struct { unsigned short begin,end,branch,limit,child,script,state; } Node;
#include "program.inc"
#include "links.inc"
_Static_assert(COUNT(intent)==COUNT(resolved),"all source actions must resolve");
typedef struct {
    unsigned short pc,stack[20],depth,active,choice,previous,lot,roll,table,queued;
    unsigned short counter[12];
    unsigned char resume,locked,armor,charge,request,side,wide,forced_root,tries,blind,paid;
    float deadline[14],started,offset;
} Think;
static const ActionSpec *current(const Think *t) {
    return t->active?&intent[t->active-1]:NULL;
}
static void stop_sequence(Think *t) {
    t->pc=0;t->depth=0;t->resume=0;t->active=0;t->choice=0;t->locked=0;t->armor=0;
    t->charge=0;t->offset=0;t->table=0;
}
#define UNIT 88.f
