"""Inputs for the local 4G recipe. Keep per-monster data inside this directory."""
CONDITIONS = [10, 20, 30]

# Threat level and hunter notes
NOTES = {544: (6, (
    'A huge, dark red Tigrex with\na roar that can strike twice.\nIts explosive attacks can also\ninflict Blastblight.',
    '體型巨大的深紅色轟龍稀少種。\n吼聲能連續震傷附近的獵人，\n爆轟也可能引發爆破異常。',
    '体型巨大的深红色轰龙稀少种。\n吼声能连续震伤附近的猎人，\n爆轰也可能引发爆破异常。'), (
    'Stay clear of its head until\nthe second roar has passed.\nIf blast powder sticks to you,\nroll to shake it off.',
    '等第二段咆哮結束後，\n再靠近頭部。\n沾上爆破粉塵時可翻滾去除。',
    '等第二段咆哮结束后，\n再靠近头部。\n沾上爆破粉尘时可翻滚去除。'))}

# Localized title, objective and client request
TEXT = {544: {
    'chS': ('大轰龙', '狩猎1头大轰龙', '塔顶传来一声巨响，\n脚下的石板都跟着震了起来。\n我以为吼声停了，刚一探头，\n第二声就把我掀翻了！'),
    'chT': ('大轟龍', '狩獵1頭大轟龍', '塔頂傳來一聲巨響，\n腳下的石板都跟著震了起來。\n我以為吼聲停了，剛一探頭，\n第二聲就把我掀翻了！'),
    'eng': ('Molten Tigrex', 'Hunt a Molten Tigrex', 'The first roar shook the\nstones beneath my boots.\nWhen I peeked out to see if\nit was over, the second one\nknocked me flat!'),
    'fre': ('Tigrex magma', 'Chasser un Tigrex magma', 'Son premier cri a fait\ntrembler les dalles. Je suis\nsorti de ma cachette et le\nsecond m’a jeté à terre !'),
    'ger': ('Explosivtigrex', 'Erjage einen Explosivtigrex.', 'Beim ersten Brüllen bebte\nder Boden. Ich streckte den\nKopf heraus und schon warf\nmich das zweite um!'),
    'ita': ('Tigrex lavico', 'Caccia un Tigrex lavico', 'Il primo ruggito ha scosso\nle pietre. Mi sono affacciato\ne il secondo mi ha steso!'),
    'spa': ('Tigrex ígneo', 'Caza un Tigrex ígneo', 'El primer rugido hizo temblar\nlas losas. Me asomé a mirar\n¡y el segundo me tiró al\nsuelo!'),
}}

# 4G quest ID, local species ID, count
HUNTS = {544: (11025, 80, 1)}

# GU donor and reward entry
DROPS = {544: ('0011405', 'rem_130320')}

# Quest icon code, column, row, texture key
CELLS = {544: (12000544, 6, 1, 'mh4g_molten_tigrex')}
