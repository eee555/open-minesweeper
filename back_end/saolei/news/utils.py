PB_GENERAL_TOP_N = 10
PB_SECTION_TOP_N = 40
LSF_GENERAL_TOP_N = 36
LSF_SECTION_TOP_N = 108
STRICT_NG_GENERAL_TOP_N = 10
EFF_GENERAL_TOP_N = 20
THRP_SECTION_MINIMUM = {'b': 1.5, 'i': 1.3, 'e': 1.2}
IOE_SECTION_MINIMUM = {'b': 1, 'i': 1, 'e': 0.9}
SECTION_FIELDS = {'pb': 'derived', 'lsf': 'changes', 'eff': 'sum'}


def target_channels(category: str, payload: dict) -> tuple[str, ...]:
    """News thresholds use one-based ranks and unrounded record values."""
    current = payload['new']
    rank = current.get('rank')
    if rank is None:
        return ()
    general = False
    section = False
    if category == 'pb':
        general, section = rank <= PB_GENERAL_TOP_N, rank <= PB_SECTION_TOP_N
    elif category == 'lsf':
        general, section = rank <= LSF_GENERAL_TOP_N, rank <= LSF_SECTION_TOP_N
    elif category == 'strict_ng':
        general = payload['field'] in ('bt', 'bb', 'it', 'ib', 'et', 'eb') and rank <= STRICT_NG_GENERAL_TOP_N
    elif category == 'eff':
        ranking, stat = payload['field'].split(':')
        if ranking == 'thrp' and stat == 'e_nf':
            general = section = current['value'] == 1
        elif ranking in ('thrp', 'thrp_rkc') and stat in THRP_SECTION_MINIMUM:
            general = rank <= EFF_GENERAL_TOP_N
            section = current['value'] >= THRP_SECTION_MINIMUM[stat]
        elif ranking == 'nf_ioe' and stat in IOE_SECTION_MINIMUM:
            general = rank <= EFF_GENERAL_TOP_N
            section = current['value'] >= IOE_SECTION_MINIMUM[stat]
        elif ranking in ('path', 'tpe'):
            general = rank <= EFF_GENERAL_TOP_N
            section = not stat.startswith('sum')
    channels = []
    if general:
        channels.append('all')
    if section:
        channels.append(category)
    return tuple(channels)


def channel_payloads(category: str, payload: dict) -> dict[str, dict]:
    extra = SECTION_FIELDS.get(category)
    main = {key: value for key, value in payload.items() if key != extra}
    return {channel: main if channel == 'all' else payload for channel in target_channels(category, payload)}
