"""Contract shared by the Designer prompt and the local plan executor."""
import re

from .design import ITEMS, ITEM_ALIASES, PRESETS, PRESET_ALIASES, plain

DIRECTIONS = {
    'center':(.5,.5), 'north':(.5,.78), 'south':(.5,.22),
    'east':(.78,.5), 'west':(.22,.5), 'northeast':(.76,.76),
    'northwest':(.24,.76), 'southeast':(.76,.24), 'southwest':(.24,.24),
}
MAX_OBJECT_GROUPS = 24

INSTRUCTIONS = ''


def catalog_context(category_for):
    groups={}
    for key,(name,_color,geometry,_width) in ITEMS.items():
        category=category_for(key)
        groups.setdefault(category,{}).setdefault(geometry,[]).append(name)
    return {'items_by_category_and_geometry':groups,'layouts':list(PRESETS)}


def matching_aliases(request):
    normalized=plain(request)
    sources=((ITEM_ALIASES,lambda key:ITEMS[key][0],'item'),
             (PRESET_ALIASES,lambda index:PRESETS[index],'layout'))
    hits=[]
    for aliases,name_for,kind in sources:
        for alias,key in aliases.items():
            term=plain(alias)
            if len(term)>=3 and re.search(r'(?<!\w)'+re.escape(term)+r'(?!\w)',normalized):
                try:
                    name=name_for(key)
                except (KeyError,IndexError):
                    continue
                hits.append({'phrase':alias,'name':name,'kind':kind})
    return sorted(hits,key=lambda entry:-len(entry['phrase']))[:16]
