"""Private item ids and Master Rank Anjanath lot tables.

Rates and prices from https://mhworld.kiranico.com/en/monsters/ZqptN/anjanath
and its linked item records. The encounter is MR even on the GU test counter.
"""
import struct

LEGACY_BASE=3180
BASE=3510
SHARD,FUR,NOSE,FANG,GEM,MANTLE,LASH,SAC=range(BASE,BASE+8)
TEAR=2129  # stock GU Large Wyvern Tear
CATALOG=[
    ('蛮颚龙的厚鳞','蠻顎龍的厚鱗','蛮顎竜の厚鱗','Anjanath Shard',2160,9,12),
    ('蛮颚龙的厚毛皮','蠻顎龍的厚毛皮','蛮顎竜の厚毛皮','Anjanath Fur',3260,9,11),
    ('蛮颚龙的重鼻骨','蠻顎龍的重鼻骨','蛮顎竜の重鼻骨','Heavy Anjanath Nosebone',4480,9,10),
    ('蛮颚龙的重牙','蠻顎龍的重牙','蛮顎竜の重牙','Anjanath Hardfang',4360,9,10),
    ('蛮颚龙的宝玉','蠻顎龍的寶玉','蛮顎竜の宝玉','Anjanath Gem',6000,7,28),
    ('蛮颚龙的天鳞','蠻顎龍的天鱗','蛮顎竜の天鱗','Anjanath Mantle',12000,11,17),
    ('蛮颚龙的韧尾','蠻顎龍的韌尾','蛮顎竜の靭尾','Anjanath Lash',4420,9,13),
    ('业炎袋','業炎袋','業炎袋','Conflagrant Sac',3400,9,29),
]
BODY=((34,SHARD),(24,FUR),(20,NOSE),(15,FANG),(5,GEM),(2,MANTLE))
TAIL=((70,LASH),(20,SHARD),(7,GEM),(3,MANTLE))
DROP=((50,SAC),(28,FANG),(22,TEAR))
HEAD=((62,FANG),(35,NOSE),(3,MANTLE))
LEG=((100,SHARD),)
HUNT=((29,FUR),(23,SHARD),(21,SAC),(14,NOSE),(10,LASH),(3,GEM))

def items():
    # GU stores rarity from zero and has no rarity 11 palette.
    desc=dict(chS="来自冰原的蛮颚龙素材。\n可出售换取金钱。",chT="來自冰原的蠻顎龍素材。\n可出售換取金錢。",
              jpn="蛮顎竜の素材。\n売却することができる。",eng="A material from Anjanath.\nCan be sold for zenny.")
    return [dict(id=BASE+i,name=dict(chS=s,chT=t,jpn=j,eng=e),description=desc,rarity=min(rare,10)-1,
                 sell_price=sell,buy_price=(sell if BASE+i==GEM else sell*10),icon_type=icon,
                 icon_color=1,max_carry=99,sort_id=BASE+i)
            for i,(s,t,j,e,sell,rare,icon) in enumerate(CATALOG)]

def validate(lot):
    if sum(w for w,_ in lot)!=100 or any(w<=0 or (not BASE<=id<BASE+len(CATALOG) and id!=TEAR)for w,id in lot):
        raise ValueError(f"Invalid lot {lot}")

def bonuses():
    result=[]
    # Both hindlegs together pay two shards, once per monster. GU chooses
    # how many capture slots to roll. The Iceborne capture and carve pools agree.
    for slot,mask,count,lot in ((0,0,1,BODY),(1,1,1,HEAD),(2,0x30,2,LEG)):
        validate(lot)
        result.append(dict(slot=slot,parts=mask,items=[[w,count,n]for w,n in lot]))
    return result

def reward(lot=HUNT):
    validate(lot)
    if len(lot)>39:raise ValueError("rRem table full")
    table=bytearray(184)
    struct.pack_into('<fIBB',table,0,1.0,1,1,len(lot))
    for i,(w,id) in enumerate(lot):
        struct.pack_into('<HBB',table,24+4*i,id,1,w)
    table[27+len(lot)*4]=255
    return bytes(table)


def carve():
    # rHagi serializes 15 sets including terminators followed by unused rows.
    slots=bytearray([255]*21)
    records=[]
    for slot,lot in ((0,BODY),(3,TAIL),(9,DROP)):
        validate(lot)
        slots[slot]=len(records)
        records.extend((w,1,id) for w,id in lot)
        records.append((255,255,0))
    count=15+sum(1 for w,_,_ in records if w!=255)
    if count>80:raise ValueError("rHagi table full")
    records.extend([(255,255,0)]*(80-len(records)))
    return b'\x03\x01\x12\x14'+bytes([count])+slots+b''.join(struct.pack('<BBH',*r)for r in records)
