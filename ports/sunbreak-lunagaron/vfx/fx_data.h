#pragma once
#include "../../../06_tools/re_efx/scene.h"

enum { LX_SPRITE, LX_MESH, LX_NODE, LX_RIBBON, LX_LINE, LX_GLINT, LX_POLY,
       LX_CHAIN, LX_LIGHTNING, LX_STREAK };
enum { LX_OVER, LX_ADD, LX_SOFT, LX_SOLID, LX_PASSES };
#define LX_TAG(c,e) ((c)*10000u+(e))

typedef struct { float base,spread; } LxPair;
typedef struct { ReVec pos,n; float u,v,alpha; } LxVertex;
typedef struct { unsigned first,num,index,count; } LxGeometry;
typedef struct {
    int first,part,parts,solid,repeat,field,animate;
    float u_speed,v_speed,u_scale,v_scale,amp,rate;
    uint32_t inner,outer;
    float edge_power,vertex_lo,vertex_hi,base_alpha;
} LxMesh;
typedef struct { ReVec pos,extent; uint32_t color; float power; } LxArea;
typedef struct {
    unsigned total,stretch;
    LxPair size,long_size,speed;
    LxArea area[4];
} LxNode;
typedef struct {
    unsigned type,pass,num,index,ambient;
    int joint,shape;
    unsigned local,axes,flags,vel_type,vel_flags,delay,loops,maximum;
    LxPair life[3],emit,interval,burst;
    ReVec pos,rot,scale,extent,spread,shape_rot;
    LxPair speed,drag,gravity,inherit;
    ReVec direction,deviation,origin,weights;
    float vel_delay,lock,release;
    LxPair angles[3],spin[3],dims[4];
    float spin_rate[3],grow[4],growth_rate[4],spin_delay;
    LxPair orbital,orbit_speed;
    uint32_t tint,variation,hot,cold;
    float power,peak,alpha,near_in,near_out,far_in,far_out;
    float blink_low,blink_high,blink_rate,offset_u,offset_v;
    unsigned tile,patterns,start,limit,uv_flags,extra;
    LxPair uv_rate;
    float length,head,tail,repeat;
    ReVec axis;
} LxLayer;
typedef struct {
    unsigned tag,first,count;
    int joint;
    unsigned ground,detach,level;
    ReVec offset,rotation,scale;
    uint32_t color;
    float search,interval,jitter; // EPVExpertAutoIsLanding only
} LxProgram;
typedef struct {
    float start,end;
    unsigned program;
    int joint;
    ReVec offset,rotation,scale;
} LxCue;
typedef struct { unsigned source,key,first,count; } LxSequence;
#include "luna_fx.inc"
