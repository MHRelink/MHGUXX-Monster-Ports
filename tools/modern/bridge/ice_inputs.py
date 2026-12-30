"""Asset names for the local, already decoded Iceborne source tree."""

MOD_ID = 'anjanath-lab'
SPECIES = 180
QUEST = 12000100
PORTRAIT = dict(code=QUEST, path=r'GUI\icon\anjanath_mr')
PORTRAIT_FILE = 'romfs/nativeNX/' + PORTRAIT['path'].replace('\\', '/') + '.tex'
GENERATED = tuple(f'{name}.inc' for name in ('actions', 'banks', 'flame', 'mixer', 'moves', 'program', 'values'))
PREPARED = ('romfs/nativeNX/arc/enemy/em180_00.arc', PORTRAIT_FILE,
            'fire/atlas0.rgba', 'fire/atlas1.rgba', *(f'audio/{i:02}.pcm' for i in range(6)))


def prepared_input(folder, relative):
    """Read a pre-fix v1.1 portrait without carrying its folder casing into the build."""
    path = folder / relative
    if relative == PORTRAIT_FILE and not path.exists():
        return folder / relative.replace('/GUI/', '/gui/')
    return path


PREFIX = "em/em100/00/"
ICON = "ui/note/tex/micon/em100_id.tex"
SOUNDS = {
    "sound/em/em100.wwbk", "sound/em/em100.wwev", "sound/em/wwcol/em100_00.wwcol",
    "sound/em/wwgp/em100_voice_add.wwgp", "sound/em/wwspl/em100.wwspl",
    "sound/wwise/windows/em100_se.nbnk", "sound/wwise/windows/em100_vo.nbnk",
}


FIRE_EFFECTS = {f"vfx/efx/em/em100/em100_{i:03}.efx" for i in (*range(13), 200, 201, 210, 211, 212) if i!=3}
SOUNDS.update({"sound/wwise/windows/em_cmn.nbnk","sound/wwise/windows/init.nbnk"})
MATERIAL_MAPS={"assets/default_tex/noise_lin.tex","assets/default_tex/sphere_bm.tex"}
SOUNDS.update(f"sound/em/wwsw/attribute_type_em{k}.wwsw" for k in ("","_effect","_wall"))


FIRE_ASSETS={f"vfx/uvs/cm/cm_{n}.uvs"for n in ("fire_901","smoke_900","light_000")}
FIRE_ASSETS.update(f"vfx/dds/cm/cm_{n.split('_')[0]}/cm_{n}_bm.tex"
                   for n in ("fire_902","fire_903","fire_904","fire_905","fire_906","fire_908","fire_909","smoke_903","light_000"))

REQUIRED = sorted({ICON} | SOUNDS | MATERIAL_MAPS | FIRE_ASSETS)


def missing_inputs(source, shared):
    return [source / key for key in REQUIRED if not (source / key).is_file()
            and not (shared and (shared / key).is_file())]
