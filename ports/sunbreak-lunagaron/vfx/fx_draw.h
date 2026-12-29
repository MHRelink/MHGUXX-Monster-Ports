#pragma once
#include "fx_particles.h"

// One indexed stream per blend mode. Each accepted job reserves its whole
// topology, so budget pressure never cuts a triangle or leaves dangling UVs.
typedef struct {
    unsigned nv,ni;
    RmSceneVertexV1 vertices[RM_SCENE_MAX_VERTICES_V1];
    uint16_t indices[RM_SCENE_MAX_INDICES_V1];
} LxBatch;
typedef struct {
    LxParticle *p;
    LxBase frame;
    float alpha,depth;
    unsigned priority;
} LxJob;
typedef struct {
    LxBatch stream[LX_PASSES];
    LxJob jobs[LX_PCOUNT];
    unsigned nv,ni,nj,thinned,budget,culled;
    float span,ground;
} LxDraw;
static LxDraw lx_draw;

static inline float lx_depth(ReVec p){
    const ReView *v=&lx_camera.view;
    return re_dot(lx_sub(p,v->eye),v->z);
}
static inline int lx_visible(ReVec p,float radius){
    const ReView *v=&lx_camera.view;
    ReVec delta=lx_sub(p,v->eye);
    float z=re_dot(delta,v->z);
    return z>-radius&&z<v->far_z+radius&&
           fabsf(re_dot(delta,v->x))<z/v->sx+radius*1.55f&&
           fabsf(re_dot(delta,v->y))<z/v->sy+radius*1.55f;
}
static inline int lx_room(unsigned nv,unsigned ni){
    return lx_draw.nv+nv<=RM_SCENE_MAX_VERTICES_V1&&lx_draw.ni+ni<=RM_SCENE_MAX_INDICES_V1;
}
static inline RmSceneVertexV1 *lx_space(unsigned pass,unsigned nv,unsigned ni,const uint16_t *idx){
    if(!lx_room(nv,ni)){++lx_draw.budget;return NULL;}
    LxBatch *b=lx_draw.stream+pass;
    RmSceneVertexV1 *p=b->vertices+b->nv;
    for(unsigned i=0;i<ni;++i)b->indices[b->ni+i]=(uint16_t)(b->nv+idx[i]);
    b->nv+=nv;b->ni+=ni;lx_draw.nv+=nv;lx_draw.ni+=ni;
    return p;
}
static inline RmSceneVertexV1 lx_corner(ReVec p,const ReTile *tile,float u,float t,uint32_t color){
    // GU grades the scene after this pass. The neutral chart reaches
    // white around input 0.36 in the arena. Keep the texture's fine
    // highlights and stay below that point on large overlapping sheets.
    const uint32_t r=((color>>24)*90u+127u)/255u;
    const uint32_t g=(((color>>16)&255u)*92u+127u)/255u;
    const uint32_t b=(((color>>8)&255u)*95u+127u)/255u;
    color=(r<<24)|(g<<16)|(b<<8)|(color&255u);
    return re_vertex(&lx_camera.view,p,tile,re_unit(u),re_unit(t),color);
}
static inline void lx_quad(unsigned pass,const RmSceneVertexV1 q[4]){
    static const uint16_t quad[]={0,1,2,2,1,3};
    RmSceneVertexV1 *out=lx_space(pass,4,6,quad);
    if(out)memcpy(out,q,4*sizeof *out);
}
static inline void lx_panel(unsigned pass,ReVec point,ReVec x,ReVec y,const ReTile *t,uint32_t color,unsigned mirror){
    ReVec a=lx_sub(point,x),b=lx_add(point,x);
    float u=(mirror&1)?1:0,v=(mirror&2)?1:0;
    RmSceneVertexV1 q[4]={lx_corner(lx_add(a,y),t,u,v,color),lx_corner(lx_add(b,y),t,1-u,v,color),
                         lx_corner(lx_sub(a,y),t,u,1-v,color),lx_corner(lx_sub(b,y),t,1-u,1-v,color)};
    lx_quad(pass,q);
}
static inline void lx_band(unsigned pass,ReVec a,ReVec b,ReVec sa,ReVec sb,
                           const ReTile *tex,float u0,float u1,uint32_t c0,uint32_t c1){
    RmSceneVertexV1 q[4]={lx_corner(lx_add(a,sa),tex,u0,0,c0),lx_corner(lx_sub(a,sa),tex,u0,1,c0),
                         lx_corner(lx_add(b,sb),tex,u1,0,c1),lx_corner(lx_sub(b,sb),tex,u1,1,c1)};
    lx_quad(pass,q);
}
// Longitudinal V for the vertical bolt and drool strips. U samples their
// narrow, luminous core. Adjacent segments share the bevel and V.
static inline void lx_strip_v(unsigned pass,ReVec a,ReVec b,ReVec sa,ReVec sb,
                              const ReTile *tex,float t0,float t1,uint32_t c0,uint32_t c1){
    RmSceneVertexV1 q[4]={lx_corner(lx_add(a,sa),tex,0,t0,c0),lx_corner(lx_sub(a,sa),tex,1,t0,c0),
                         lx_corner(lx_add(b,sb),tex,0,t1,c1),lx_corner(lx_sub(b,sb),tex,1,t1,c1)};
    lx_quad(pass,q);
}
static inline ReVec lx_along(ReVec axis,ReVec point){
    return lx_dir(re_cross(axis,lx_sub(point,lx_camera.view.eye)),lx_camera.view.x);
}
static inline ReVec lx_expose(ReVec tint,float brightness){
    float k=fmaxf(.001f,fmaxf(tint.x,fmaxf(tint.y,tint.z)));
    float range=fminf(1,k*sqrtf(fmaxf(.01f,brightness)));
    return re_mul(tint,range/k);
}
static inline ReVec lx_tint(const LxParticle *p){
    const LxLayer *l=p->em->layer;
    ReVec c=re_rgb(l->tint);
    float w=re_unit(p->t/fmaxf(1,p->rise+p->keep+p->fade));
    if(l->hot!=0xffffffffu||l->cold!=0xffffffffu){
        ReVec grade=re_mix(re_rgb(l->hot),re_rgb(l->cold),w);
        c=lx_mul(c,re_mix(re_vec(1,1,1),grade,.84f));
    }
    if(l->type==LX_GLINT||l->type==LX_STREAK){
        c=re_mix(c,re_rgb(l->variation),p->seedf*.48f);
    }
    c=lx_mul(c,re_rgb(p->em->parent->prog->color));
    c=lx_expose(c,l->power);
    // A GU SDR surface has no Sunbreak HDR tonemapper. Preserve the
    // ice-blue chroma when layered against the arena's warm ground.
    if(!l->ambient&&l->pass!=LX_SOLID&&!(l->num==180&&l->index<6)){
        float strength=l->type==LX_GLINT?.35f:l->type==LX_RIBBON?.68f:.57f;
        c=lx_mul(c,re_mix(re_vec(1,1,1),re_vec(.23f,.60f,1),strength));
    }
    return c;
}
static inline float lx_opacity(const LxParticle *p){
    const LxLayer *l=p->em->layer;
    float hue=(l->tint>>24)*(1.f/255.f)*l->alpha;
    float power=fminf(1,log2f(l->power+l->peak+1)*.16f);
    if(l->pass==LX_SOLID)return hue;
    if(l->type==LX_RIBBON||l->type==LX_CHAIN)return hue*(.56f+.23f*power);
    if(l->type==LX_LINE)return hue*(l->num==100?.44f:.21f);
    if(l->type==LX_MESH){
        if(l->pass==LX_ADD)return hue*.28f;
        const LxMesh *m=lx_meshes+l->extra;
        if(m->outer)return hue*.82f;
        if(l->ambient)return hue*.78f;
        if(l->num==182)return hue*.13f;
        return hue*m->base_alpha*(.31f+.18f*power);
    }
    if(l->pass==LX_ADD)return hue*(.55f+.28f*power);
    if(l->pass==LX_SOFT)return hue*(.28f+.14f*power);
    if(l->num==163)return hue*.63f;
    if(l->num==186||l->num==187||l->num==188||l->num==189)return hue*.72f;
    return hue*(l->ambient?.68f:.46f);
}
// MSAA attachments are depth-test only. Split a rotating mist sheet at
// the real shell/foot contact instead of cutting its bright middle off
// exactly on the ground. Preserve the original UVs across both polygons.
typedef struct { ReVec pos; float u,v; } LxMist;
static unsigned lx_slice(LxMist *out,const LxMist *in,unsigned n,float y,int side){
    unsigned count=0;
    for(unsigned i=0;i<n;++i){
        const LxMist a=in[i?i-1:n-1],b=in[i];
        float ha=(a.pos.y-y)*side,hb=(b.pos.y-y)*side;
        if((ha<0&&hb>0)||(ha>0&&hb<0)){
            float w=ha/(ha-hb);
            out[count++]=(LxMist){re_mix(a.pos,b.pos,w),lx_mix(a.u,b.u,w),lx_mix(a.v,b.v,w)};
        }
        if(hb>=0)out[count++]=b;
    }
    return count;
}
static void lx_mist(unsigned pass,ReVec point,ReVec x,ReVec y,const ReTile *t,ReVec rgb,
                    float alpha,unsigned mirror,float floor,float falloff){
    float u=(mirror&1)?1:0,v=(mirror&2)?1:0;
    ReVec a=lx_sub(point,x),b=lx_add(point,x);
    const LxMist corners[4]={{lx_add(a,y),u,v},{lx_add(b,y),1-u,v},
                              {lx_sub(b,y),1-u,1-v},{lx_sub(a,y),u,1-v}};
    LxMist upper[5],lower[5],edge[6];
    unsigned nt=lx_slice(upper,corners,4,floor+falloff,1);
    unsigned n=lx_slice(lower,corners,4,floor+falloff,-1);
    unsigned nb=lx_slice(edge,lower,n,floor,1);
    if(nt<3)nt=0;
    if(nb<3)nb=0;
    if(!nt&&!nb)return;
    uint16_t idx[21];unsigned ni=0;
    for(unsigned layer=0;layer<2;++layer){
        unsigned start=layer?nt:0,size=layer?nb:nt;
        for(unsigned i=2;i<size;++i){
            idx[ni++]=(uint16_t)start;
            idx[ni++]=(uint16_t)(start+i-1);
            idx[ni++]=(uint16_t)(start+i);
        }
    }
    RmSceneVertexV1 *out=lx_space(pass,nt+nb,ni,idx);
    if(!out)return;
    for(unsigned i=0;i<nt+nb;++i){
        const LxMist c=i<nt?upper[i]:edge[i-nt];
        float fade=i<nt?1.f:re_unit((c.pos.y-floor)/falloff);
        out[i]=lx_corner(c.pos,t,c.u,c.v,re_color(rgb,alpha*fade));
    }
}
static void lx_sprite(const LxJob *j){
    const LxParticle *p=j->p;
    const LxLayer *l=p->em->layer;
    ReVec extent=lx_size(p),rot=lx_angles(p);
    ReVec x=lx_camera.view.x,y=lx_camera.view.y,centre=j->frame.p;
    bool tiny=l->type==LX_GLINT||l->type==LX_STREAK;
    if(l->type==LX_POLY){
        LxBase b=lx_rotation(j->frame,rot);x=b.x;y=b.y;
    }else if(l->type==LX_STREAK){
        ReVec v=lx_vector(&j->frame,p->velocity);
        v=re_mad(v,lx_camera.view.z,-re_dot(lx_camera.view.z,v));
        y=lx_dir(v,y);x=lx_dir(re_cross(lx_camera.view.z,y),x);
        extent.y*=re_clip(lx_len(v)*.42f,1.25f,5.f);
    }else lx_turn(&x,&y,rot.z);
    float a=j->alpha*lx_opacity(p);
    float w=fabsf(extent.x)*UNIT,h=fabsf(extent.y)*UNIT;
    if(tiny){
        float pixel=j->depth/(360*lx_camera.view.sy);
        float min_size=fmaxf(.5f,pixel*1.3f);
        if(w<min_size){a*=sqrtf(w/min_size);w=min_size;}
        h=fmaxf(h,min_size);
    }
    if(w<.04f||h<.04f||a<.004f)return;
    if(l->type==LX_SPRITE&&l->num!=180){
        // Avoid a full-screen opaque card if the quest camera enters a cloud.
        a*=re_unit((j->depth-lx_camera.view.near_z)/fmaxf(1,.72f*fmaxf(w,h)));
    }
    x=re_mul(x,w*.5f);y=re_mul(y,h*.5f);
    centre=re_mad(re_mad(centre,x,2*l->offset_u),y,2*l->offset_v);
    ReVec color=lx_tint(p);
    unsigned mirror=(((l->uv_flags>>3)&1)&p->variant)|(((l->uv_flags>>4)&2)&p->variant);
    unsigned pass=l->pass;
    if(l->type==LX_SPRITE&&pass==LX_SOFT&&fmaxf(w,h)>UNIT*.46f)pass=LX_OVER;
    if(l->type==LX_SPRITE&&fminf(w,h)>UNIT*.7f){
        const LxSystem *sys=p->em->parent;
        bool contact=sys->prog->ground||sys->shell==0||sys->shell==4||sys->shell==7||
                     sys->shell==8||sys->shell==11;
        float floor=contact?sys->base.p.y:lx_draw.ground;
        float falloff=re_clip(fminf(w,h)*.22f,UNIT*.23f,UNIT*1.1f);
        float r=fabsf(x.y)+fabsf(y.y);
        if(centre.y+r<=floor)return;
        if(centre.y-r<floor+falloff){
            lx_mist(pass,centre,x,y,lx_texture(p),color,a,mirror,floor,falloff);
            return;
        }
    }
    lx_panel(pass,centre,x,y,lx_texture(p),re_color(color,a),mirror);
}
static void lx_ribbon(const LxJob *j,float time){
    const LxParticle *p=j->p;
    const LxEmitter *e=p->em;
    const LxLayer *l=e->layer;
    const LxTrail *h=e->trail;
    if(!h||h->count<2)return;
    ReVec tint=lx_tint(p),size=lx_size(p),side={0};
    const ReTile *tex=lx_texture(p);
    float width=fabsf(size.x)*UNIT*.5f;
    float alpha=j->alpha*lx_opacity(p),len=fmaxf(l->length,.3f)*UNIT;
    float age_limit=re_clip(4+1.55f*l->length,5,19),distance=0;
    if(l->type==LX_CHAIN){age_limit=14;len=UNIT*1.5f;}
    float prev=0;
    uint32_t prev_color=0;
    for(unsigned i=0;i<h->count;++i){
        const LxPoint *q=h->point+i;
        ReVec direction=lx_sub(h->point[i?i-1:0].point,h->point[i+1<h->count?i+1:i].point);
        if(i)distance+=lx_len(lx_sub(q->point,q[-1].point));
        float t=fmaxf(distance/len,(time-q->time)/age_limit);
        if(t>=1&&i==0)break;
        t=re_unit(t);
        ReVec edge=lx_along(direction,q->point);
        if(l->num==178||l->num==182||l->num==183){
            if(re_dot(q->side,edge)<0)edge=re_mul(edge,-1);
            edge=lx_dir(re_mix(edge,q->side,.76f),edge);
        }
        if(i&&re_dot(edge,side)<0)edge=re_mul(edge,-1);
        edge=re_mul(edge,width*lx_mix(l->head,l->tail,t));
        uint32_t color=re_color(tint,alpha*(1-t*t));
        if(i){
            if(l->type==LX_CHAIN)
                lx_strip_v(l->pass,q[-1].point,q->point,side,edge,tex,prev,t,prev_color,color);
            else lx_band(l->pass,q[-1].point,q->point,side,edge,tex,prev,t,prev_color,color);
        }
        prev=t;side=edge;prev_color=color;
        if(t>=1)break;
    }
}
static void lx_line(const LxJob *j){
    const LxParticle *p=j->p;
    const LxSystem *s=p->em->parent;
    const LxLayer *l=p->em->layer;
    ReVec size=lx_size(p);
    bool beam=s->shell==10;
    ReVec a=beam?s->base.p:j->frame.p,z=beam?s->base.z:lx_dir(lx_vector(&j->frame,l->axis),j->frame.z);
    float len=beam?s->span:fabsf(size.x)*l->length*UNIT;
    if(len<.5f)return;
    ReVec end=re_mad(a,z,len);
    ReVec side=lx_along(z,a);
    float width=fabsf(size.x)*UNIT*.5f;
    ReVec c=lx_tint(p);
    float alpha=j->alpha*lx_opacity(p);
    lx_band(beam?l->pass:LX_OVER,a,end,re_mul(side,l->head*width),re_mul(side,l->tail*width),
            lx_texture(p),0,1,re_color(c,alpha),re_color(c,alpha*.74f));
}

static void lx_swarm(const LxJob *j,unsigned quota){
    const LxParticle *p=j->p;
    const LxLayer *l=p->em->layer;
    const LxSystem *sys=p->em->parent;
    const LxNode *node=lx_nodes+l->extra;
    const ReTile *tile=lx_texture(p);
    float duration=fmaxf(1,p->rise+p->keep+p->fade);
    bool along=sys->shell==10;
    float travel=along?fmaxf(1,sys->span/UNIT):fmaxf(.45f,lx_len(lx_sub(node->area[3].pos,node->area[0].pos)));
    ReVec scale=lx_mul(l->scale,sys->scale);
    unsigned n=node->total<quota?node->total:quota;
    if(n<node->total)lx_draw.thinned+=node->total-n;
    for(unsigned k=0;k<n;++k){
        unsigned seed=p->seed+0x879da91u*k;
        float speed=node->speed.base+(2*lx_noise(seed+3)-1)*node->speed.spread;
        float f=lx_held(l)||!l->loops?lx_fract(lx_noise(seed+8)+speed*p->t/(60*travel)):
                re_unit(p->t/duration*(.82f+.32f*lx_noise(seed+8)));
        unsigned id=(unsigned)(f*3);if(id>2)id=2;
        const LxArea *a=node->area+id,*b=a+1;
        float u=f*3-id;
        ReVec pos=re_mix(a->pos,b->pos,u);
        ReVec r=re_mix(a->extent,b->extent,u);
        ReVec rv=re_vec(2*lx_noise(seed)-1,2*lx_noise(seed+1)-1,2*lx_noise(seed+2)-1);
        float radius=.33f+.67f*lx_noise(seed+4);
        ReVec offset=re_mul(lx_mul(r,lx_dir(rv,re_vec(1,0,0))),radius);
        if(along)pos.z=f*travel;
        ReVec point=lx_at(along?&sys->base:&j->frame,lx_mul(lx_add(pos,offset),scale));
        if(!lx_visible(point,18))continue;
        float power=lx_mix(a->power,b->power,u);
        ReVec color=lx_expose(re_mix(re_rgb(a->color),re_rgb(b->color),u),power);
        float size=UNIT*(node->size.base+(2*lx_noise(seed+7)-1)*node->size.spread);
        float alpha=j->alpha*re_unit(f*8+.12f)*re_unit((1-f)*5)*(.67f+.32f*lx_noise(seed+6));
        float pixel=lx_depth(point)/(360*lx_camera.view.sy);
        if(size<pixel*1.25f){
            alpha*=sqrtf(re_unit(size/fmaxf(.01f,pixel*1.25f)));size=pixel*1.25f;
        }
        if(alpha<.015f||size<=0)continue;
        ReVec x=lx_camera.view.x,y=lx_camera.view.y;
        float h=size;
        if(node->stretch){
            ReVec z=along?sys->base.z:lx_vector(&j->frame,lx_sub(b->pos,a->pos));
            x=lx_along(z,point);y=lx_dir(z,y);
            h=fmaxf(h,UNIT*(node->long_size.base+(lx_noise(seed+9)*2-1)*node->long_size.spread));
        }else lx_turn(&x,&y,lx_noise(seed+14)*LX_TAU+p->t*.021f);
        if(!lx_room(4,6)){lx_draw.thinned+=n-k;break;}
        lx_panel(l->pass,point,re_mul(x,.5f*size),re_mul(y,.5f*h),tile,re_color(color,alpha),0);
    }
}
static void lx_shock(const LxJob *j){
    const LxParticle *p=j->p;
    const LxLayer *l=p->em->layer;
    const unsigned steps=l->extra;
    const float radius=.18f*fabsf(lx_size(p).x)*UNIT;
    unsigned cycle=(unsigned)floorf(p->t/3.5f);
    const ReTile *tile=lx_texture(p);
    ReVec color=lx_tint(p);
    for(unsigned i=0;i<3;++i){
        unsigned seed=p->seed+177*i+cycle*7;
        float ang=lx_noise(seed)*LX_TAU;
        ReVec dir=re_vec(sinf(ang),lx_noise(seed+1)-.6f,cosf(ang));
        float step=UNIT*(l->length+l->head*(2*lx_noise(seed+29)-1))/steps;
        ReVec pos=j->frame.p,side=re_mul(lx_along(dir,pos),radius);
        uint32_t rgba=re_color(color,j->alpha*lx_opacity(p));
        for(unsigned m=0;m<steps;++m){
            ReVec a=re_mad(pos,dir,step);
            a.y+=step*(lx_noise(seed+2+m)-.5f)*1.65f;
            ReVec edge=lx_along(lx_sub(a,pos),pos);
            if(re_dot(edge,side)<0)edge=re_mul(edge,-1);
            edge=re_mul(edge,radius);
            lx_strip_v(LX_ADD,pos,a,side,edge,tile,(float)m/steps,(float)(m+1)/steps,rgba,rgba);
            side=edge;pos=a;
        }
    }
}
static void lx_mesh(const LxJob *j,bool low){
    const LxParticle *p=j->p;
    const LxLayer *l=p->em->layer;
    const LxMesh *m=lx_meshes+l->extra;
    unsigned part=m->part;
    if(m->parts>1&&m->animate)part=(part+(unsigned)(m->rate*p->t))%m->parts;
    unsigned start=m->first+part*2;
    const LxGeometry *mesh=lx_geometry+start;
    if(low||!lx_room(mesh->num,mesh->count))++mesh;
    if(!lx_room(mesh->num,mesh->count)){++lx_draw.thinned;return;}
    ReVec size=lx_size(p);
    if(fabsf(size.x*size.y*size.z)<.000001f)return;
    LxBase b=lx_rotation(j->frame,lx_angles(p));
    ReVec color=lx_tint(p);
    // Soil meshes store a dark diffuse multiplier. Supplying it unchanged
    // as an unlit vertex colour double-darkens the albedo in GU. Approximate
    // the outdoor diffuse contribution before directional shading. Leave
    // bright materials (especially the ice panorama) on their own curve.
    if(m->solid&&fmaxf(color.x,fmaxf(color.y,color.z))<.25f)
        color=re_mul(re_vec(sqrtf(color.x),sqrtf(color.y),sqrtf(color.z)),1.56f);
    float alpha=j->alpha*lx_opacity(p);
    if(alpha<.003f)return;
    if(l->pass==LX_SOLID&&b.p.y<p->em->parent->base.p.y-UNIT*9)return;
    const ReTile *tile=lx_tiles+l->tile;
    unsigned pass=l->pass;
    if(pass==LX_SOFT&&l->num!=182)pass=LX_OVER;
    RmSceneVertexV1 *out=lx_space(pass,mesh->num,mesh->count,lx_indices+mesh->index);
    if(!out)return;
    ReVec toward=lx_dir(lx_sub(lx_camera.view.eye,b.p),b.z);
    ReVec light=re_vec(-.31f,.83f,.46f);
    float time=p->t/60;
    float du=lx_fract(m->u_speed*time),dv=lx_fract(m->v_speed*time);
    for(unsigned k=0;k<mesh->num;++k){
        const LxVertex *pt=&lx_vertices[mesh->first+k];
        ReVec vertex=pt->pos,normal=lx_vector(&b,pt->n);
        if(m->field&&m->amp>0){
            unsigned iu=(unsigned)(lx_fract(pt->u+time*.17f)*32)&31;
            unsigned iv=(unsigned)(lx_fract(pt->v-time*.14f)*32)&31;
            float displacement=lx_field[m->field-1][iv*32+iu]/255.f-.5f;
            vertex=re_mad(vertex,pt->n,m->amp*displacement);
        }
        ReVec point=lx_at(&b,lx_mul(vertex,size));
        float cosine=fabsf(re_dot(normal,toward)),edge=1-re_unit(cosine);
        ReVec rgb=color;
        float coverage=alpha*lx_mix(m->vertex_lo,m->vertex_hi,re_unit(pt->alpha));
        float u=pt->u,v=pt->v;
        if(m->solid){
            float sun=re_unit(re_dot(light,normal));
            float shine=powf(re_unit(re_dot(normal,lx_dir(lx_add(light,toward),toward))),13.f);
            rgb=re_mul(rgb,.62f+.41f*sun);
            if(l->num==185||l->num==163||l->num==182)
                rgb=re_mix(rgb,re_vec(.88f,.97f,1),re_unit(.46f*edge*edge+.65f*shine));
        }else if(m->repeat>1){
            u=(u*m->u_scale+du)/m->repeat;v=(v*m->v_scale+dv)/m->repeat;
            if(u<0||u>1)u=lx_fract(u);
            if(v<0||v>1)v=lx_fract(v);
            if(m->outer){
                float fresnel=powf(edge,m->edge_power);
                ReVec ice=re_mix(re_rgb(m->inner),re_rgb(m->outer),fresnel);
                rgb=re_mix(rgb,ice,.48f);
                rgb=re_mad(rgb,re_vec(.08f,.28f,.52f),.64f+.36f*fresnel);
                coverage*=.72f+.28f*edge;
            }else if(l->num==182&&l->index>=34&&l->index<=35){
                rgb=re_mix(re_vec(.25f,.52f,.87f),re_rgb(l->hot),edge);
                coverage*=.65f+edge;
            }else coverage*=.57f+.43f*cosine;
        }
        out[k]=lx_corner(point,tile,u,v,re_color(rgb,coverage));
    }
}
static int lx_job_compare(const void *va,const void *vb){
    const LxJob *a=va,*b=vb;
    if(a->priority!=b->priority)return a->priority<b->priority?-1:1;
    if(a->depth!=b->depth)return a->depth>b->depth?-1:1;
    return (a->p>b->p)-(a->p<b->p);
}
static unsigned lx_priority(const LxLayer *l){
    if(l->type==LX_LINE||l->type==LX_RIBBON||l->type==LX_CHAIN||l->type==LX_POLY)return 0;
    if(l->type==LX_SPRITE)return 1;
    if(l->type==LX_MESH&&(l->num==178||l->num==182||l->num==183))return 2;
    if(l->type==LX_MESH&&l->num==185)return 3;
    if(l->type==LX_LIGHTNING)return 4;
    if(l->type==LX_NODE||l->type==LX_GLINT||l->type==LX_STREAK)return 5;
    return l->ambient?7:6;
}
static void lx_collect(LxPlayer *s){
    for(unsigned i=0;i<LX_PASSES;++i)lx_draw.stream[i].nv=lx_draw.stream[i].ni=0;
    lx_draw.nj=lx_draw.nv=lx_draw.ni=lx_draw.thinned=lx_draw.budget=lx_draw.culled=0;
    lx_draw.ground=s->ground;
    lx_draw.span=fmaxf(.00001f,re_depth_span(&lx_camera.view,s->root.p,.65f*UNIT));
    unsigned mesh_weight=0,mesh_idx=0,detail=0;
    for(unsigned i=0;i<COUNT(s->pt);++i){
        LxParticle *p=s->pt+i;
        if(!p->em)continue;
        const LxLayer *l=p->em->layer;
        float alpha=lx_alpha(p);
        if(alpha<.002f)continue;
        LxBase frame=lx_position(p);
        float depth=lx_depth(frame.p);
        float radius=l->type==LX_GLINT?UNIT*.5f:l->type==LX_MESH&&l->pass==LX_SOLID?UNIT*3:UNIT*9;
        if(!lx_visible(frame.p,radius)&&l->type!=LX_LINE&&l->type!=LX_RIBBON){++lx_draw.culled;continue;}
        alpha*=re_camera_fade(depth*(100/UNIT),l->near_in,l->near_out,l->far_in,l->far_out);
        if(!(alpha>.001f))continue;
        lx_draw.jobs[lx_draw.nj++]=(LxJob){p,frame,alpha,depth,lx_priority(l)};
        if(l->type==LX_NODE)detail+=lx_nodes[l->extra].total;
        else if(l->type==LX_GLINT||l->type==LX_STREAK)++detail;
        else if(l->type==LX_MESH){
            const LxMesh *m=&lx_meshes[l->extra];
            const LxGeometry *g=&lx_geometry[m->first+m->part*2];
            mesh_weight+=g->num;mesh_idx+=g->count;
        }
    }
    bool low=mesh_weight>3800||mesh_idx>11520||mesh_weight+detail*4>5000;
    qsort(lx_draw.jobs,lx_draw.nj,sizeof(LxJob),lx_job_compare);
    float sample=fminf(1,(low?520.f:860.f)/fmaxf(1,(float)detail));
    for(unsigned i=0;i<lx_draw.nj;++i){
        const LxJob *job=&lx_draw.jobs[i];
        const LxLayer *l=job->p->em->layer;
        switch(l->type){
        case LX_MESH:lx_mesh(job,low&&job->priority>2);break;
        case LX_RIBBON:case LX_CHAIN:lx_ribbon(job,s->time);break;
        case LX_LINE:lx_line(job);break;
        case LX_NODE:lx_swarm(job,(unsigned)ceilf(lx_nodes[l->extra].total*sample));break;
        case LX_LIGHTNING:lx_shock(job);break;
        case LX_GLINT:case LX_STREAK:
            if(lx_noise(job->p->variant)>sample){++lx_draw.thinned;break;}
            lx_sprite(job);break;
        default:lx_sprite(job);break;
        }
    }
}
static int lx_submit(void){
    const unsigned order[]={LX_SOLID,LX_OVER,LX_SOFT,LX_ADD};
    int result=0;
    for(unsigned k=0;k<COUNT(order);++k){
        unsigned mode=order[k];
        const LxBatch *batch=&lx_draw.stream[mode];
        if(!batch->nv)continue;
        unsigned flags=RM_SCENE_INDEXED_V1|RM_SCENE_TEXTURED_V1;
        if(mode==LX_ADD||mode==LX_SOFT)flags|=RM_SCENE_ADDITIVE_V1;
        if(mode==LX_SOFT)flags|=RM_SCENE_DEPTH_FADE_V1|RM_SCENE_SOFT_EDGE_V1;
        RmSceneIndexedV1 out={{sizeof out,RM_SCENE_VERSION_V1,flags,batch->nv,batch->vertices},
                              lx_draw.span,batch->ni,batch->indices};
        if(lx_send(host,&out.batch))result|=1<<mode;
    }
    return result;
}
