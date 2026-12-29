#pragma once
// Relink actions v1 is optional. The native V2 ABI and the 16 sound/FX
// anchors are identical in both manifests.
static RmNativeMonsterActionV1 send_action;
static RmNativeMonsterActionStateV1 read_action;
static RmNativeMonsterTraceV1 trace_terrain;
static bool action_enabled;
typedef RmMonsterActionV1 Edit;
typedef RmMonsterActionStateV1 Snapshot;
typedef struct {uint8_t a,b;float t;} CollisionPoint;
typedef struct {uint8_t a,b;float radius;} CollisionShape;
typedef struct {uint8_t first,count,shell,priority;} CollisionRow;
typedef struct {uint16_t row,start,stop,require,exclude,latch;} CollisionKey;
typedef struct {uint16_t first,count;} CollisionSpan;
typedef struct {float q[4],p[3];} LayerPose;
typedef struct {float frame,rgb[3];} HeatRGB;
typedef struct {float frame,gain;} HeatGain;
typedef struct {uint16_t move,start,stop,first,moving;} QuillSpan;
#include "actions.inc"
_Static_assert(LENGTH(col_spans)==MOVE_COUNT && LENGTH(authored_nose)==MOVE_COUNT &&
               LENGTH(authored_fall)==MOVE_COUNT,"incorrect motion graph");
_Static_assert(sizeof(Edit)==80 && sizeof(Snapshot)==56,"unexpected monster actions ABI");

enum {FREE_SLOT,ATTACHED,FRONT,BLAST};
typedef struct {
    uint32_t epoch;
    uint8_t kind,key,part;
} HitSlot;
typedef struct {
    float from[3],to[3],limit,scale;
    bool ready,arrived,wall;
} Jet;
typedef struct {
    // Per-actor layer clocks. The GU motion clock can restart while the
    // folded snout finishes opening or the exposed membranes keep breathing.
    float nose,fin,heat,flash,fade;
    float quill;
    unsigned tail_group;
    bool bristled;
    LayerPose fin_last[12],fin_from[12];
    bool closing,tucking,heated,initialized,nose_visible,fin_visible;
} FormPhase;
typedef struct {
    HitSlot slots[RM_ACTION_SLOTS];
    uint32_t epoch,hit,fired;
    Jet jet;
    FormPhase phase;
    unsigned issued;
    bool warned;
} ActionTrack;
