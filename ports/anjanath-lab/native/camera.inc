#include "../../../06_tools/re_efx/scene.h"
_Static_assert(sizeof(ReCamera)==60,"GU 1.4.0 camera ABI");
static ReDraw canvas;
static bool camera_ready;
static float (*adjust_aspect)(float);
static float (*adjust_fov)(float,float);
static void camera_update(void) {
    // Same quest camera as GU bindings scene/camera.rs. Read-only and valid on
    // the game thread. The renderer consumes a private copy of every vertex.
    uint32_t manager=0,address=0;
    ReCamera view={0};
    camera_ready=RM_HOST_HAS_FIELD(host,guest_read_bytes)&&
       !host->guest_read_bytes(host,0x2326504u,&manager,sizeof manager)&&
       manager && manager<UINT32_MAX-88 &&
       !host->guest_read_bytes(host,manager+84,&address,sizeof address)&&
       address && address<UINT32_MAX-108 &&
       !host->guest_read_bytes(host,address+48,&view,sizeof view);
    if(!camera_ready)return;
    // The runtime adjusts the projection at matrix construction time rather
    // than storing its FOV multiplier in the underlying GU camera.
    if(adjust_aspect && adjust_fov) {
        view.aspect=adjust_aspect(view.aspect);
        view.fov=adjust_fov(view.fov*.01745329252f,view.aspect)*57.295779513f;
    }
    camera_ready=re_begin(&canvas,&view);
}
static ReVec vec3(const float q[3]){return re_vec(q[0],q[1],q[2]);}
#define EXT_SYMBOL(name,ptr) do { AnjaSymbol sym=ANJA_EXPORT(host,name); memcpy(&(ptr),&sym,sizeof(sym)); } while(0)
