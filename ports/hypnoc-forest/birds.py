"""One source of truth for each original FZ asset, GU actor and Hub hunt."""
from dataclasses import dataclass
from pathlib import Path
from hashlib import sha256

if not __debug__:
    raise SystemExit('Run without -O so that input and output validation is active.')

ROOT = Path(__file__).resolve().parent
REPOSITORY = ROOT.parents[1]
OWNER = 'hypnoc-forest'
MAP = 78
VERSION = '0.3.0'

def checked(path, digest):
    buf = path.read_bytes()
    if sha256(buf).hexdigest() != digest:
        raise ValueError(f'Input differs from reviewed resource: {path}')
    return buf

def translated(jp,en,tw,cn):
    return [jp,en,None,None,None,None,None,tw,cn]

@dataclass(frozen=True)
class Bird:
    source: int
    picture: int
    pac: str
    variant: int
    module: str
    names: list
    about: list
    tips: list
    unlock: int
    payout: tuple
    rates: tuple
    titles: dict

    @property
    def tag(self): return f'em174_{self.variant:02}'
    @property
    def species(self): return 174 + 256*self.variant
    @property
    def quest(self): return 11974001 + self.variant
    @property
    def icon(self): return 19774 + 4*self.variant
    @property
    def stars(self): return 1 + self.variant
    @property
    def key(self): return f'GUI/hypnoc/{self.tag}'

BIRDS = (
    Bird(74,65,'e359d0c4e16fba71c00e6966a8f233400f737e6d682da5560a13363ba1c54bd6',0,OWNER,
         translated('ヒプノック','Hypnocatrice','眠鳥','眠鸟'),
         translated('眠りを誘う息を吐く鳥竜。','A Bird Wyvern with a soporific breath.','棲息樹海的鳥龍，吐息能使人入眠。','栖息树海的鸟龙，吐息能使人入眠。'),
         translated('連続キックに注意。','Dodge its breath sideways. Mind the kicks!','橫向躲開吐息，近身提防連踢。','横向躲开吐息，近身提防连踢。'),
         11106,(800,7800,450),(4.6,.8,7.36),{
        'chS':('树海的催眠曲','讨伐一头眠鸟','巡林人接连在大树下睡着了。\r\n从营地经6区前往7区，\r\n小心它的连踢和睡眠吐息！'),
        'chT':('樹海的催眠曲','討伐一頭眠鳥','巡林人接連在大樹下睡著了。\r\n從營地經6區前往7區，\r\n小心牠的連踢和睡眠吐息！'),
        'eng':('Great Forest Lullaby','Slay a Hypnocatrice','Head through Area 6 to Area 7.\r\nSidestep the sleep volleys and\r\nwatch out for those kicks!'),
        'fre':('Berceuse sylvestre','Terrasser un Hypnocatrice'),
        'spa':('Nana del Gran Bosque','Abate a un Hypnocatrice'),
        'ita':('Ninna nanna nel bosco','Uccidi un Hypnocatrice'),
        'ger':('Wiegenlied im Wald','Erlege einen Hypnocatrice')}),
    Bird(78,68,'d036babbee5e2e4899e6a76a58f822ec6f9ad11fd09b846fd100e705eb528d50',1,'mhfz-em078',
         translated('ヒプノック繁殖期','Breeding Hypnocatrice','蒼眠鳥','苍眠鸟'),
         translated('繁殖期に羽が青く染まった眠鳥。','A Hypnocatrice in blue breeding plumage.','繁殖期的眠鳥，羽色轉為鮮豔的蒼藍。','繁殖期的眠鸟，羽色转为鲜艳的苍蓝。'),
         translated('遠くからの睡眠ブレスに注意。','Watch for volleys of sleep breath at range.','拉開距離時也要留意睡眠吐息。','拉开距离时也要留意睡眠吐息。'),
         11203,(1000,9900,560),(5.2,.8,8.32),{
        'chS':('树海的苍蓝求偶歌','讨伐一头苍眠鸟','苍蓝的羽毛落满了林道，\r\n求偶的啼声一响，守卫就睡着了！\r\n从营地经6区赶往7区吧。'),
        'chT':('樹海的蒼藍求偶歌','討伐一頭蒼眠鳥','蒼藍的羽毛落滿了林道，\r\n求偶的啼聲一響，守衛就睡著了！\r\n從營地經6區趕往7區吧。'),
        'eng':('Courtship in Blue','Slay a Breeding Hypnocatrice','Blue feathers line the trail.\r\nTake the path from camp through\r\nArea 6 to Area 7.'),
        'fre':('Parade en bleu','Terrasser un Hypnocatrice bleu'),
        'spa':('Cortejo azul','Abate a un Hypnocatrice azul'),
        'ita':('Corteggiamento blu','Uccidi un Hypnocatrice blu'),
        'ger':('Balz in Blau','Erlege einen blauen Hypnocatrice')}),
    Bird(82,72,'63343764c03892f5b1604903915720bf2f26bfc661163babcfcd6de1ce0b09c8',2,'mhfz-em082',
         translated('ヒプノック希少種','Silver Hypnocatrice','蒼白眠鳥','苍白眠鸟'),
         translated('白銀の羽をまとう眠鳥の希少種。','A rare Hypnocatrice with silvery feathers.','披著銀白羽毛的眠鳥稀少種。','披着银白羽毛的眠鸟稀少种。'),
         translated('横跳びの後の蹴りに注意。','Keep moving as it sidesteps and kicks.','留意側跳後的追踢，落地前及時避開。','留意侧跳后的追踢，落地前及时避开。'),
         11302,(1300,12600,720),(5.8,.8,9.28),{
        'chS':('银羽掠过树海','讨伐一头苍白眠鸟','刚才还在眼前的白影，\r\n眨眼就从侧面踢了过来！\r\n经6区前往7区，当心它落地。'),
        'chT':('銀羽掠過樹海','討伐一頭蒼白眠鳥','剛才還在眼前的白影，\r\n眨眼就從側面踢了過來！\r\n經6區前往7區，當心牠落地。'),
        'eng':('Silver over the Forest','Slay a Silver Hypnocatrice','Through Area 6, into Area 7.\r\nWatch for a sidestep followed\r\nby a kick from your flank!'),
        'fre':('Plumes d’argent','Terrasser un Hypnocatrice argenté'),
        'spa':('Plumas de plata','Abate a un Hypnocatrice plateado'),
        'ita':('Ali d’argento','Uccidi un Hypnocatrice argenteo'),
        'ger':('Silber im Wald','Erlege einen Silber-Hypnocatrice')}),
)
