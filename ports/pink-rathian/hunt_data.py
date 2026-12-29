"""Inputs for the local 4G recipe. Keep per-monster data inside this directory."""
CONDITIONS = [10, 20, 30, 40]

# Threat level and hunter notes
NOTES = {257: (5, (
    'A pink-scaled Rathian. She can\nchange the angle of a tail flip\nin midair. The barbs on her tail\ncarry a powerful poison.',
    '覆有櫻色鱗片的雌火龍亞種。\n翻身時能調整尾擊的方向，\n尾棘中藏有劇毒。',
    '覆有樱色鳞片的雌火龙亚种。\n翻身时能调整尾击的方向，\n尾棘中藏有剧毒。'), (
    'Watch her hips as she takes off.\nShe can strike to either side.\nLeave room to dodge a second\nflip and carry Antidotes.',
    '起飛時注意腰部的朝向。\n尾巴能掃到左右兩側，\n閃過第一擊後也別急著靠近。\n出發前備好解毒藥。',
    '起飞时留意腰部的朝向。\n尾巴能扫到左右两侧，\n闪过第一击后也别急着靠近。\n出发前备好解毒药。'))}

# Localized title, objective and client request
TEXT = {257: {
    'chS': ('樱火龙', '狩猎1头樱火龙', '一头樱火龙守在塔顶。\n我刚躲开正面的甩尾，\n她就侧身翻起，毒棘擦过了肩甲。\n请带上解毒药，再去找她。'),
    'chT': ('櫻火龍', '狩獵1頭櫻火龍', '一頭櫻火龍守在塔頂。\n我才躲開正面的甩尾，\n牠就側身翻起，毒棘擦過了肩甲。\n請帶上解毒藥，再去找牠。'),
    'eng': ('Pink Rathian', 'Hunt a Pink Rathian', 'I dodged her tail once. Then\nshe twisted in midair and a\npoison barb grazed my arm.\nPack Antidotes before you\nclimb the Tower.'),
    'fre': ('Rathian sakura', 'Chasser une Rathian sakura', 'Sa queue passe aussi de côté.\nUne épine a frôlé mon bras !\nPrenez des antidotes avant\nde monter à la tour.'),
    'ger': ('Rosa Rathian', 'Erjage eine Rosa Rathian.', 'Beim Salto dreht sie sich\nzur Seite. Ein Giftstachel\nhat mich fast erwischt!\nNimm Gegengift mit.'),
    'ita': ('Rathian rosa', 'Caccia una Rathian rosa', 'Quando si volta in aria,\nla coda colpisce di lato.\nPorta degli antidoti prima\ndi salire sulla torre.'),
    'spa': ('Rathian rosa', 'Caza una Rathian rosa', 'Al girar en el aire, ataca\ncon la cola de lado. Llévate\nantídotos antes de subir\na la torre.'),
}}

# 4G quest ID, local species ID, count
HUNTS = {257: (10833, 3, 2)}

# GU donor and reward entry
DROPS = {257: ('0011210', 'rem_130010')}

# Quest icon code, column, row, texture key
CELLS = {257: (12000257, 2, 0, 'mh4g_pink_rathian')}
