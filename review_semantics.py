"""Local semantic helpers for Review selections."""
import re
import unicodedata


_ACTION_PATTERNS = {
    'Preserve': (
        r'\bpreserv\w*', r'\bprotect\w*', r'\bkeep\w*', r'\bretain\w*',
        r'\bconserv\w*', r'\bmaintain\w*', r'\bpreservad\w*',
        r'\bmanteng\w*', r'\bconserv\w*', r'\bleav\w*', r'\bremain\w*',
    ),
    'Remove': (
        r'\bremov\w*', r'\bdelet\w*', r'\bclear\w*', r'\bdemolish\w*',
        r'\bremov\w*', r'\belimin\w*', r'\bretir\w*',
    ),
    'Transform': (
        r'\btransform\w*', r'\brenovat\w*', r'\breplac\w*', r'\bconvert\w*',
        r'\bredesign\w*', r'\bmodify\w*', r'\bremodel\w*', r'\btransform\w*',
        r'\brenov\w*', r'\bsustituy\w*', r'\bconviert\w*', r'\bmodific\w*',
    ),
    'Add': (
        r'\badd\w*',         r'\bcreat\w*', r'\bintroduc\w*', r'\binstall\w*', r'\bplac\w*',
        r'\bbuild\w*', r'\bnew\b', r'\banad\w*', r'\bpon\w*',
        r'\bcoloc\w*', r'\bcrea\w*',
        r'\bincorpor\w*', r'\bconstruy\w*',
    ),
}

_CATEGORY_ALIASES = {
    'tree': ('tree', 'trees', 'arbol', 'arboles', 'vegetation'),
    'building': ('building', 'buildings', 'edificio', 'edificios'),
    'road': ('road', 'roads', 'street', 'streets', 'carretera', 'carreteras'),
    'path': ('path', 'paths', 'trail', 'trails', 'walking path', 'walking paths',
             'camino', 'caminos', 'sendero'),
    'pedestrian path': ('pedestrian path', 'pedestrian paths', 'walking path', 'camino peatonal'),
    'playground': ('playground', 'playgrounds', 'play area', 'zona de juegos'),
    'swing': ('swing', 'swings', 'columpio', 'columpios'),
    'park': ('park', 'parks', 'parque', 'parques'),
    'bench': ('bench', 'benches', 'bench seat', 'banco', 'bancos'),
    'fountain': ('fountain', 'fountains', 'fuente', 'fuentes'),
}


def _normalise(text):
    value = unicodedata.normalize('NFKD', str(text or '').casefold())
    return ''.join(char for char in value if not unicodedata.combining(char))


def _category_terms(name):
    normal = _normalise(name).strip()
    terms = [normal] if normal else []
    for key, aliases in _CATEGORY_ALIASES.items():
        if any(re.search(r'(?<!\w)' + re.escape(_normalise(alias)) + r'(?!\w)', normal)
               for alias in aliases):
            terms.extend(_normalise(alias) for alias in aliases)
    return tuple(dict.fromkeys(term for term in terms if term))


def suggested_names(prompt):
    text = _normalise(prompt)
    found = []
    for name, aliases in _CATEGORY_ALIASES.items():
        positions = [match.start()
                     for alias in aliases
                     for match in re.finditer(r'(?<!\w)' + re.escape(_normalise(alias)) + r'(?!\w)', text)]
        if positions:
            label = 'Pedestrian Path' if name == 'path' else name.title()
            found.append((min(positions), label))
    ordered = []
    for _, label in sorted(found):
        if label not in ordered:
            ordered.append(label)
    return ordered + ['Custom Name']


def requests_site_design(prompt):
    text = _normalise(prompt)
    verbs = r'(?:create|design|generate|redesign|make|plan|build|crea\w*|disen\w*|genera\w*|proyect\w*)'
    places = r'(?:park|garden|landscape|site|plaza|courtyard|playground|public space|parque|jardin|paisaje|solar|plaza)'
    return bool(re.search(r'\b' + verbs + r'\b.{0,90}\b' + places + r'\b', text))


def infer_action(name, prompt, kind):
    """Return a locally inferred action, or None when the prompt is ambiguous."""
    text = _normalise(prompt)
    terms = _category_terms(name)
    category_positions = []
    for term in terms:
        for match in re.finditer(r'(?<!\w)' + re.escape(term) + r'(?!\w)', text):
            category_positions.append((match.start(), match.end()))
        # English plural and common Spanish plural endings for custom labels.
        if not term.endswith('s'):
            for match in re.finditer(r'(?<!\w)' + re.escape(term) + r's(?!\w)', text):
                category_positions.append((match.start(), match.end()))
    if category_positions:
        patterns = [(action, pattern) for action, values in _ACTION_PATTERNS.items()
                    for pattern in values]
        action_matches = []
        negative_matches = []
        for action, pattern in patterns:
            for match in re.finditer(pattern, text):
                prefix = text[max(0, match.start() - 24):match.start()].rstrip()
                if re.search(r'(?:\bnot|\bnever|\bdon.t|\bdo not|\bshould not|\bmust not|\bcannot|\bwithout|\bavoid|\bno|\bsin|\bevites?)(?:\s+(?:be|to|ever))*\s*$', prefix):
                    negative_matches.append((match.start(), match.end(), action))
                else:
                    action_matches.append((match.start(), match.end(), action))
        actions = []
        blocked = False
        for start, end in category_positions:
            preceding = [(cue_end, action) for cue_start, cue_end, action in action_matches
                         if cue_end <= start and start - cue_end <= 100]
            if preceding:
                nearest = max(position for position, _ in preceding)
                distance = start - nearest
                nearest_actions = {action for position,action in preceding if position==nearest}
                nearby = [(min(abs(start-position),abs(position-end)),action)
                          for position,_,action in negative_matches
                          if (position <= start and start-position <= 100)
                          or (position >= end and position-end <= 50)]
                if nearby and min(nearby)[0] < distance and any(
                 action in nearest_actions for d,action in nearby if d==min(nearby)[0]):
                    blocked = True
                    continue
                actions.extend((distance, action) for position, action in preceding
                               if position == nearest)
            else:
                following = [(cue_start, action) for cue_start, cue_end, action in action_matches
                             if cue_start >= end and cue_start - end <= 50]
                if following:
                    nearest = min(position for position, _ in following)
                    distance = nearest - end
                    nearest_actions = {action for position,action in following if position==nearest}
                    nearby = [(min(abs(start-position),abs(position-end)),action)
                              for position,_,action in negative_matches
                              if (position <= start and start-position <= 100)
                              or (position >= end and end-position <= 50)]
                    if nearby and min(nearby)[0] < distance and any(
                     action in nearest_actions for d,action in nearby if d==min(nearby)[0]):
                        blocked = True
                        continue
                    actions.extend((distance, action) for position, action in following
                                   if position == nearest)
                elif any((position <= start and start-position <= 100)
                         or (position >= end and position-end <= 50)
                         for position, _, _ in negative_matches):
                    blocked = True
        if actions:
            nearest = min(distance for distance, _ in actions)
            choices = {action for distance, action in actions if distance == nearest}
            if len(choices) == 1:
                action = choices.pop()
                if action == 'Add' and kind == 'polygon' and 'park' in terms:
                    return 'Transform'
                return action
        if blocked:
            return None
    if kind == 'point':
        return 'Add'
    if kind == 'line' and any(term in ('path', 'pedestrian path', 'road')
                              for term in terms):
        return 'Add'
    return None


def contract_operation(action):
    """Map UI actions to the operation values supported by the current contract."""
    return 'Transform' if action == 'Add' else 'Preserve' if action == 'Hard Preserve' else action


def feature_instruction(name, action, extra='', integrate=True, kind=None, marker=None):
    name = str(name or 'feature').strip()
    statements = {
        'Preserve': (
            'Preserve {name} in place; blend naturally. Appearance may change.'
            if integrate else
            'Keep {name} source pixels unchanged.'
        ),
        'Hard Preserve': 'Keep {name} source pixels unchanged; protected locally.',
        'Transform': 'Transform {name} within the marked shape.',
        'Remove': 'Remove {name} within the marked shape.',
        'Add': 'Add {name} at the marked location.',
    }
    instruction = statements.get(action, 'Apply the design prompt to this {name}.').format(name=name)
    if action == 'Add' and kind:
        spatial = {'line': 'Follow the entire centerline; choose width from the user instructions and context.',
                   'polygon': 'Match the marked footprint and boundary.',
                   'point': 'Center the object at the marked point.'}
        instruction = 'Create new ' + name + '. ' + spatial.get(kind, spatial['polygon'])
        if marker is not None:
            instruction = f'Manual guide {marker}: ' + instruction + ' Replace blue marks with realistic imagery; no labels.'
    detail = str(extra or '').strip()
    if detail:
        instruction += ' ' + detail
    return instruction
