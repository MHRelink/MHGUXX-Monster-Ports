"""Inputs for the local 4G recipe. Keep per-monster data inside this directory."""
CONDITIONS = [10, 20, 30, 40]

# Threat level and hunter notes
NOTES = {258: (6, (
    'A blue-scaled Rathalos. It can\nlink several attacks together\nwithout touching the ground.\nIts talons are venomous.',
    '披著蒼藍鱗片的火龍亞種。\n擅長在空中連續發動攻擊，\n腳爪帶有劇毒。',
    '披着苍蓝鳞片的火龙亚种。\n擅长在空中连续发动攻击，\n脚爪带有剧毒。'), (
    'Keep the wyvern in sight as it\nturns above you. Move out of the\npath of its claws and wait for\nit to land before closing in.',
    '牠在空中轉向時，要留意腳爪。\n先避開俯衝的路線，等牠落地，\n再找機會靠近。',
    '它在空中转向时，要留意脚爪。\n先避开俯冲的路线，等它落地，\n再找机会靠近。'))}

# Localized title, objective and client request
TEXT = {258: {
    'chS': ('苍火龙', '狩猎1头苍火龙', '塔顶的影子又绕了回来。\n只听见翅膀扇动了两下，\n那对带毒的爪子就到了眼前。\n它升空时，千万别只盯着嘴。'),
    'chT': ('蒼火龍', '狩獵1頭蒼火龍', '塔頂的影子又繞了回來。\n只聽見翅膀拍了兩下，\n那對帶毒的爪子就到了眼前。\n牠升空時，千萬別只盯著嘴。'),
    'eng': ('Azure Rathalos', 'Hunt an Azure Rathalos', 'I saw a shadow circle the\nTower. Two wingbeats later,\nthose venomous talons were\nat my throat. Watch his feet\nas well as his jaws!'),
    'fre': ('Rathalos azur', 'Chasser un Rathalos azur', 'Son ombre a survolé la tour.\nDeux battements plus tard,\nses serres étaient sur moi.\nAttention à leur venin !'),
    'ger': ('Azur-Rathalos', 'Erjage einen Azur-Rathalos.', 'Zwei Flügelschläge, dann\nwaren die Giftklauen schon\nan meiner Kehle. Achte auch\nauf seine Füße!'),
    'ita': ('Rathalos azzurro', 'Caccia un Rathalos azzurro', 'Ho visto la sua ombra sulla\ntorre. In due battiti d’ali\nmi era addosso. Attento agli\nartigli velenosi!'),
    'spa': ('Rathalos celeste', 'Caza un Rathalos celeste', 'Vi su sombra en la torre.\nEn dos aleteos lo tenía\nencima. ¡Cuidado con sus\ngarras venenosas!'),
}}

# 4G quest ID, local species ID, count
HUNTS = {258: (10917, 4, 1)}

# GU donor and reward entry
DROPS = {258: ('0011306', 'rem_130020')}

# Quest icon code, column, row, texture key
CELLS = {258: (12000258, 5, 0, 'mh4g_azure_rathalos')}
