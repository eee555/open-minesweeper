export type VideoPreviewPlacement = 'above' | 'split' | 'below';

export interface VideoPreviewLayout {
    mode: VideoPreviewPlacement;
    dataPlacement: 'top' | 'bottom';
    boardPlacement: 'top' | 'bottom';
    dataOffset: number;
    boardOffset: number;
    dataMaxHeight: number;
    boardMaxHeight: number;
}

const GAP = 8;

/** Choose both panels together so independent Popper flips cannot make them overlap. */
export function videoPreviewLayout(above: number, below: number, dataHeight: number, boardHeight: number, previous?: VideoPreviewPlacement): VideoPreviewLayout {
    const top = Math.max(0, above - GAP);
    const bottom = Math.max(0, below - GAP);
    const combined = dataHeight + boardHeight + (boardHeight > 0 ? GAP : 0);
    const overflow = {
        above: Math.max(0, combined - top),
        split: boardHeight > 0 && top >= Math.min(32, dataHeight) && bottom >= Math.min(32, boardHeight)
            ? Math.max(0, dataHeight - top) + Math.max(0, boardHeight - bottom)
            : Infinity,
        below: Math.max(0, combined - bottom),
    };
    const choices: VideoPreviewPlacement[] = ['split', 'above', 'below'];
    const mode = previous !== undefined && overflow[previous] === 0 && overflow.split !== 0
        ? previous
        : choices.reduce((best, candidate) => (overflow[candidate] < overflow[best] ? candidate : best));
    const available = mode === 'above' ? top : bottom;
    const scale = mode === 'split' ? 1 : Math.min(1, Math.max(0, available - (boardHeight > 0 ? GAP : 0)) / Math.max(1, dataHeight + boardHeight));
    const dataMaxHeight = Math.max(1, mode === 'split' ? top : dataHeight * scale);
    const boardMaxHeight = Math.max(1, mode === 'split' ? bottom : boardHeight * scale);
    return {
        mode,
        dataPlacement: mode === 'below' ? 'bottom' : 'top',
        boardPlacement: mode === 'above' ? 'top' : 'bottom',
        dataOffset: mode === 'above' && boardHeight > 0 ? GAP * 2 + Math.min(boardHeight, boardMaxHeight) : GAP,
        boardOffset: mode === 'below' ? GAP * 2 + Math.min(dataHeight, dataMaxHeight) : GAP,
        dataMaxHeight,
        boardMaxHeight,
    };
}
