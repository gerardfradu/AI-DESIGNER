"""Local validation for the existing image-edit request contract."""
import base64
import binascii
import math
import re
import struct
import zlib


MAX_PROMPT_CHARACTERS = 2000
MAX_REVIEW_SELECTIONS = 40
MAX_AREA_PARTS = 40
MAX_GROUP_MEMBERS = 500
MAX_GROUP_TOTAL_MEMBERS = 4000
MAX_GROUP_TOTAL_VERTICES = 64000
_PNG_SIGNATURE = b'\x89PNG\r\n\x1a\n'
_FEATURE_OPERATIONS = {'Preserve', 'Transform', 'Remove'}
_GUIDE_FIELDS = {'features', 'target', 'route', 'branches', 'summary', 'corridor'}


def inspection_prompt(prompt):
    original = str(prompt or '').strip()
    if len(original) > MAX_PROMPT_CHARACTERS:
        raise ValueError('Prompt exceeds the 2,000-character limit. Shorten the original prompt.')
    additions = (
        '\nPrioritize requested features; trace road/path centerlines and branches; omit uncertain geometry.',
        '\nTrace road/path centerlines and branches; omit uncertain geometry.',
        '\nTrace roads and paths; omit uncertain geometry.',
        '',
    )
    for addition in additions:
        if len(original) + len(addition) <= MAX_PROMPT_CHARACTERS:
            return original + addition
    raise ValueError('Prompt exceeds the 2,000-character limit. Shorten the original prompt.')


def point_ring(center, radius, map_width, map_height):
    try:
        x, y = float(center[0]), float(center[1])
        radius = float(radius)
        map_width, map_height = float(map_width), float(map_height)
    except (TypeError, ValueError, IndexError):
        raise ValueError('Point and radius must be numeric.') from None
    if (not all(math.isfinite(value) for value in (x, y, radius, map_width, map_height))
            or not 0 <= x <= 1000 or not 0 <= y <= 1000
            or radius <= 0 or map_width <= 0 or map_height <= 0):
        raise ValueError('Point radius and map dimensions must be positive finite values.')
    return [
        [
            max(0, min(1000, x + radius * 1000 / map_width * math.cos(index * 2 * math.pi / 32))),
            max(0, min(1000, y + radius * 1000 / map_height * math.sin(index * 2 * math.pi / 32))),
        ]
        for index in range(32)
    ]


def _png_info(encoded, label):
    if not isinstance(encoded, str) or not encoded:
        raise ValueError(f'{label} is missing; the image request requires a PNG.')
    try:
        data = base64.b64decode(encoded, validate=True)
    except (binascii.Error, ValueError):
        raise ValueError(f'{label} is not valid base64 PNG data.') from None
    if not data.startswith(_PNG_SIGNATURE):
        raise ValueError(f'{label} is not a PNG image.')

    offset = len(_PNG_SIGNATURE)
    dimensions = None
    color_type = None
    bit_depth = None
    saw_idat = False
    saw_iend = False
    while offset < len(data):
        if offset + 12 > len(data):
            raise ValueError(f'{label} has a truncated PNG chunk.')
        length = struct.unpack_from('>I', data, offset)[0]
        end = offset + 12 + length
        if end > len(data):
            raise ValueError(f'{label} has a truncated PNG chunk.')
        chunk_type = data[offset + 4:offset + 8]
        chunk_data = data[offset + 8:offset + 8 + length]
        expected_crc = struct.unpack_from('>I', data, offset + 8 + length)[0]
        actual_crc = zlib.crc32(chunk_type + chunk_data) & 0xffffffff
        if expected_crc != actual_crc:
            raise ValueError(f'{label} failed PNG integrity validation.')
        if offset == len(_PNG_SIGNATURE):
            if chunk_type != b'IHDR' or length != 13:
                raise ValueError(f'{label} is not a supported PNG crop.')
            width, height, bit_depth, color_type, compression, filtering, interlace = struct.unpack(
                '>IIBBBBB', chunk_data
            )
            if (width <= 0 or height <= 0 or compression != 0
                    or filtering != 0 or interlace not in (0, 1)):
                raise ValueError(f'{label} has unsupported PNG dimensions or encoding.')
            dimensions = (width, height)
        elif chunk_type == b'IHDR':
            raise ValueError(f'{label} contains multiple PNG headers.')
        elif chunk_type == b'IDAT':
            saw_idat = True
        elif chunk_type == b'IEND':
            if length != 0:
                raise ValueError(f'{label} has an invalid PNG end chunk.')
            saw_iend = True
            offset = end
            break
        offset = end

    if not saw_idat or not saw_iend or offset != len(data):
        raise ValueError(f'{label} is incomplete or contains trailing data.')
    if bit_depth != 8:
        raise ValueError(f'{label} must use an 8-bit PNG encoding.')
    return dimensions, color_type


def _validate_points(points, label, minimum, maximum):
    if not isinstance(points, (list, tuple)) or not minimum <= len(points) <= maximum:
        raise ValueError(f'{label} must contain between {minimum} and {maximum} points.')
    for point in points:
        if not isinstance(point, (list, tuple)) or len(point) != 2:
            raise ValueError(f'{label} contains an invalid coordinate.')
        try:
            x, y = float(point[0]), float(point[1])
        except (TypeError, ValueError):
            raise ValueError(f'{label} contains a non-numeric coordinate.') from None
        if not math.isfinite(x) or not math.isfinite(y) or not 0 <= x <= 1000 or not 0 <= y <= 1000:
            raise ValueError(f'{label} coordinates must be finite values from 0 to 1000.')


def validate_group_members(kind,members):
    if kind not in ('point','line','polygon') or not isinstance(members,list) or not 1<=len(members)<=MAX_GROUP_MEMBERS:
        raise ValueError('Invalid geometry group (1–500 parts).')
    vertices=0
    minimum={'point':1,'line':2,'polygon':3}[kind]
    for member in members:
        if not isinstance(member,list) or not 1<=len(member)<=(16 if kind=='polygon' else 1):
            raise ValueError('Invalid grouped geometry rings.')
        for path in member:
            _validate_points(path,'Grouped geometry',minimum,1 if kind=='point' else 128)
            if any(type(v) not in (int,float) for pt in path for v in pt) or len(set(map(tuple,path)))<minimum:
                raise ValueError('Degenerate grouped geometry.')
            vertices+=len(path)
    return vertices


def group_budget(features):
    count=vertices=0
    for data in features:
        if 'members' in data:
            count+=len(data['members'])
            vertices+=validate_group_members(data['geometry_type'],data['members'])
    if count>MAX_GROUP_TOTAL_MEMBERS or vertices>MAX_GROUP_TOTAL_VERTICES:
        raise ValueError(f'Composition supports at most {MAX_GROUP_TOTAL_MEMBERS:,} grouped parts and {MAX_GROUP_TOTAL_VERTICES:,} grouped vertices. Simplify or reduce your selections.')
    return count,vertices


def _validate_features(guides):
    features = guides.get('features', [])
    if not isinstance(features, (list, tuple)) or len(features) > MAX_REVIEW_SELECTIONS:
        raise ValueError(f'Review supports up to {MAX_REVIEW_SELECTIONS} named selections per generation.')
    region_ids=set()
    group_ids=set(); groups=[]
    total_region_points=0
    for index, feature in enumerate(features, 1):
        label = f'Review selection {index}'
        if not isinstance(feature, dict):
            raise ValueError(f'{label} has an invalid format.')
        name = feature.get('name')
        if not isinstance(name, str) or not name.strip() or len(name) > 100:
            raise ValueError(f'{label} needs a name of 1 to 100 characters.')
        if feature.get('operation') not in _FEATURE_OPERATIONS:
            raise ValueError(f'{label} uses an unsupported operation.')
        instruction = feature.get('instruction', '')
        if not isinstance(instruction, str) or len(instruction) > 400:
            raise ValueError(f'{label} instruction exceeds 400 characters.')
        kind = feature.get('kind')
        minimum = 2 if kind == 'line' else 3 if kind == 'polygon' else None
        if minimum is None:
            raise ValueError(f'{label} has an unsupported geometry kind.')
        if 'members' in feature:
            gkind=feature.get('geometry_type')
            number=feature.get('group_id')
            action=feature.get('action')
            if (type(number)!=int or not 1<=number<=MAX_REVIEW_SELECTIONS or number in group_ids
                    or gkind not in ('point','line','polygon') or kind!=('line' if gkind=='line' else 'polygon')
                    or any(key in feature for key in ('points','regions','center','area_id','marker'))
                    or action not in ('Add','Transform','Remove','Preserve')
                    or ('Transform' if action=='Add' else action)!=feature['operation']
                    or type(feature.get('hard',False))!=bool or (feature.get('hard') and action!='Preserve')
                    or not isinstance(feature.get('color'),str) or not re.fullmatch(r'#[0-9a-fA-F]{6}',feature['color'])):
                raise ValueError(f'{label} has invalid group metadata.')
            group_ids.add(number);groups.append(feature)
        else:
            _validate_points(feature.get('points'), label, minimum, 128)
        if 'regions' in feature:
            number=feature.get('area_id')
            regions=feature['regions']
            if (kind!='polygon' or type(number)!=int or not 1<=number<=100000 or number in region_ids
                    or not isinstance(regions,list) or not 1<=len(regions)<=MAX_AREA_PARTS
                    or not isinstance(feature.get('color'),str) or not re.fullmatch(r'#[0-9a-fA-F]{6}',feature['color'])):
                raise ValueError(f'{label} has invalid numbered area guidance.')
            region_ids.add(number)
            _validate_points([feature.get('anchor')],label+' label',1,1)
            rings=0
            for polygon in regions:
                if not isinstance(polygon,list) or not 1<=len(polygon)<=48:
                    raise ValueError(f'{label} has invalid polygon rings.')
                rings+=len(polygon)
                for ring in polygon:
                    _validate_points(ring,label+' ring',3,128)
                    if len(set(map(tuple,ring)))<3:raise ValueError(f'{label} has a degenerate ring.')
                    total_region_points+=len(ring)
            if rings>48 or total_region_points>2048:
                raise ValueError('Numbered area guidance is too complex.')
        width = feature.get('width')
        if kind == 'line':
            try:
                width = float(width)
            except (TypeError, ValueError):
                raise ValueError(f'{label} needs a positive line width.') from None
            if not math.isfinite(width) or width <= 0:
                raise ValueError(f'{label} needs a positive line width.')
    group_budget(groups)


def validate_edit_payload(prompt, source_png, mask_png, expected_size, guides):
    if not isinstance(prompt, str):
        raise ValueError('The generation prompt must be text.')
    if len(prompt) > MAX_PROMPT_CHARACTERS:
        raise ValueError(
            f'The original prompt contains {len(prompt)} characters; '
            f'the limit is {MAX_PROMPT_CHARACTERS}. Shorten the prompt before generating.'
        )
    if not isinstance(guides, dict):
        raise ValueError('Review produced invalid spatial guides.')
    unexpected = set(guides) - _GUIDE_FIELDS
    if unexpected:
        raise ValueError('Review produced fields outside the supported image-edit contract.')

    source_size, source_type = _png_info(source_png, 'Source crop')
    mask_size, mask_type = _png_info(mask_png, 'Edit mask')
    if source_type not in (2, 6):
        raise ValueError('Source crop must be an 8-bit RGB or RGBA PNG.')
    if mask_type not in (4, 6):
        raise ValueError('Edit mask must be an 8-bit grayscale-alpha or RGBA PNG.')
    if not isinstance(expected_size, (list, tuple)) or len(expected_size) != 2:
        raise ValueError('The selected output dimensions are invalid.')
    try:
        expected_size = (int(expected_size[0]), int(expected_size[1]))
    except (TypeError, ValueError):
        raise ValueError('The selected output dimensions are invalid.') from None
    if source_size != expected_size:
        raise ValueError(
            f'Source crop is {source_size[0]}×{source_size[1]}, '
            f'but the selected output is {expected_size[0]}×{expected_size[1]}.'
        )
    if mask_size != source_size:
        raise ValueError(
            f'Edit mask is {mask_size[0]}×{mask_size[1]}, '
            f'but the source crop is {source_size[0]}×{source_size[1]}.'
        )

    _validate_features(guides)
    target = guides.get('target', [])
    if target:
        _validate_points(target, 'Target guide', 1, 24)
    route = guides.get('route', [])
    if route:
        _validate_points(route, 'Route guide', 2, 128)
    branches = guides.get('branches', [])
    if not isinstance(branches, (list, tuple)) or len(branches) > 5:
        raise ValueError('Review supports up to 5 route branches.')
    for index, branch in enumerate(branches, 1):
        _validate_points(branch, f'Route branch {index}', 2, 128)
    summary = guides.get('summary', '')
    if not isinstance(summary, str) or len(summary) > 360:
        raise ValueError('Review summary exceeds 360 characters.')
    corridor = guides.get('corridor')
    if corridor is not None:
        try:
            corridor = float(corridor)
        except (TypeError, ValueError):
            raise ValueError('The route width is invalid.') from None
        if not math.isfinite(corridor) or corridor <= 0:
            raise ValueError('The route width must be positive.')

    return source_size
