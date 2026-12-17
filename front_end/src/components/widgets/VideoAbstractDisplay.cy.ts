import { MinesweeperBoard } from '@putianyi888/vue3-minesweeper-board';
import { defineComponent, h } from 'vue';

import VideoAbstractDisplay from './VideoAbstractDisplay.vue';

import { videoDescriptionStore } from '@/components/VideoList/columnStore';
import { defaultVideoDescription } from '@/components/VideoList/presets';
import i18n from '@/i18n';
import { VideoAbstract } from '@/utils/videoabstract';
import { mockVideoInfo } from '@cy/support/videoInfo';

describe('<VideoAbstractDisplay />', () => {
    beforeEach(() => {
        videoDescriptionStore.columns.value = defaultVideoDescription();
    });
    it('loads missing parsed fields by ID without requesting metadata or inventing an upload date', () => {
        mockVideoInfo([{ id: 42, software: 'a', timems: 12345, bv: 100, cl: 30, ce: 20 }]);
        cy.mount(VideoAbstractDisplay, { props: { id: 42 }, global: { plugins: [i18n] } });
        cy.wait('@parsedVideoInfo').its('request.query.ids').should('eq', '42');
        cy.get('.descriptions').should('contain.text', '12.345').and('contain.text', '100');
        cy.get('.descriptions dd').should('have.length', 11);
        cy.get('@videoMetadata.all').should('have.length', 0);
    });

    it('renders absent data as placeholders and invalid dates as NaN without invented dates', () => {
        cy.mount(VideoAbstractDisplay, { global: { plugins: [i18n] } });
        cy.get('.descriptions dd').should('have.length', 11).and('have.text', '—'.repeat(11));
        cy.get('.descriptions').should('not.contain.text', 'NaN').and('not.contain.text', 'Invalid Date');
        cy.get('img').should('not.exist');
        cy.get<ComponentWrapper<typeof VideoAbstractDisplay>>('@vue').then((wrapper) => wrapper.setProps({
            video: { software: 'a', level: 'e', mode: '00', timems: 12345, bv: 100, upload_time: 'invalid', end_time: new Date(NaN) },
        }));
        cy.get('.descriptions dd').should('have.length', 11);
        cy.get('.descriptions').should('contain.text', '12.345').and('contain.text', '100').and('not.contain.text', 'Invalid Date');
        cy.get('img').should('have.length', 1);
        cy.get<ComponentWrapper<typeof VideoAbstractDisplay>>('@vue').then((wrapper) => wrapper.setProps({ video: null }));
        cy.get('.descriptions dd').should('have.length', 11).and('have.text', '—'.repeat(11));
    });

    it('keeps valid zero statistics and accepts a complete VideoAbstract', () => {
        cy.mount(VideoAbstractDisplay, {
            props: { video: new VideoAbstract({ id: 1, software: 'e', level: 'b', mode: '00', timems: 0, bv: 0, cl: 0, ce: 0, board: null, upload_time: '2026-10-22T00:00:00Z', state: 'c' }) },
            global: { plugins: [i18n] },
        });
        cy.get('.descriptions dd').eq(2).should('have.text', '0.000');
        cy.get('.descriptions dd').eq(3).should('have.text', '0');
    });

    it('renders general data, typed booleans and clamps item widths in narrow containers', () => {
        videoDescriptionStore.columns.value = [
            { id: 'level', type: 'data', key: 'time', expr: 'level', width: 3 },
            { id: 'nf', type: 'bool', key: 'NF', expr: 'flag == 0', width: 1 },
            { id: 'values', type: 'data', key: 'Values', expr: '[bv, timems / 1000]', width: 2 },
        ];
        const video = new VideoAbstract({ id: 1, software: 'a', mode: '00', level: 'c16_30_150', bv: 100, timems: 12345, flag: 1, board: null });
        cy.mount(defineComponent({ expose: [], render: () => h('div', { style: 'width: 11rem' }, [h(VideoAbstractDisplay, { video })]) }), { global: { plugins: [i18n] } });
        cy.get('.descriptions dt').eq(0).should('have.text', 'time');
        cy.get('.descriptions dd').eq(0).should('have.text', 'c16_30_150');
        cy.get('.descriptions [role=img]').should('have.attr', 'aria-label', 'false').and('have.class', 'text-danger').find('.pi-times').should('exist');
        cy.get('.descriptions dd').eq(2).should('contain.text', '100').and('contain.text', '12.345');
        cy.get('.descriptions').should(($grid) => {
            const [grid] = $grid;
            const items = [...grid.children].map((item) => item.getBoundingClientRect());
            expect(items).to.have.length(3);
            items.forEach((item, index) => {
                expect(item.width).to.be.closeTo(grid.clientWidth, 0.5);
                if (index > 0) expect(item.top).to.be.at.least(items[index - 1].bottom - 0.5);
            });
        });
        cy.then(() => {
            videoDescriptionStore.columns.value = [];
        });
        cy.get('.descriptions').should('not.exist');
    });

    it('renders an inline static board below descriptions and reuses a complete supplied video', () => {
        mockVideoInfo([]);
        const data = { id: 43, software: 'e', level: 'c2_3_2', mode: '00' as const, timems: 12345, bv: 4, board: Uint8Array.of(0x21) };
        const video = new VideoAbstract(data);
        cy.mount(VideoAbstractDisplay, { props: { video }, global: { plugins: [i18n] } });
        cy.get('[data-cy=video-board-preview]').should('have.attr', 'aria-label', 'Replay board preview');
        cy.get('.description-layout').next().should('have.attr', 'data-cy', 'video-board-preview');
        cy.get('.video-board-preview__board').should('have.css', 'pointer-events', 'none');
        cy.get<ComponentWrapper<typeof VideoAbstractDisplay>>('@vue').should((wrapper) => {
            const board = wrapper.findComponent(MinesweeperBoard);
            expect(board.props('board')).to.deep.equal([[16, 2, 1], [1, 2, 16]]);
            expect(board.props('size')).to.equal('auto');
        });
        cy.get('@parsedVideoInfo.all').should('have.length', 0);
        cy.get<ComponentWrapper<typeof VideoAbstractDisplay>>('@vue').then((wrapper) => wrapper.setProps({ video: new VideoAbstract({ ...data, board: null }) }));
        cy.get('[data-cy=video-board-preview]').should('not.exist');
        cy.get<ComponentWrapper<typeof VideoAbstractDisplay>>('@vue').then((wrapper) => wrapper.setProps({ video: new VideoAbstract({ ...data, board: new Uint8Array() }) }));
        cy.get('[data-cy=video-board-preview]').should('not.exist');
    });

    it('fits the board to its container when the available width shrinks and grows', () => {
        const video = new VideoAbstract({ id: 43, software: 'e', level: 'c2_3_2', mode: '00', timems: 12345, bv: 4, board: Uint8Array.of(0x21) });
        cy.mount(defineComponent({
            expose: [],
            render: () => h('div', { style: 'width: 240px', 'data-cy': 'preview-container' }, [h(VideoAbstractDisplay, { video })]),
        }), { global: { plugins: [i18n] } });
        for (const width of [240, 120, 360]) {
            cy.get('[data-cy=preview-container]').invoke('css', 'width', `${width}px`);
            cy.get('[data-cy=video-board-preview]').should(($preview) => {
                const [preview] = $preview;
                const board = preview.querySelector('.minesweeper-board-content');
                if (board === null) throw new Error('Missing board renderer');
                const bounds = board.getBoundingClientRect();
                expect(preview.getBoundingClientRect().width).to.be.closeTo(width, 0.5);
                expect(bounds.width).to.be.closeTo(width, 0.5);
                expect(bounds.height).to.be.closeTo(width * 2 / 3, 0.5);
            });
        }
    });

    it('loads the board for a partial VideoAbstract through the shared parsed batch', () => {
        mockVideoInfo([{ id: 44, software: 'e', level: 'c2_3_2', board: 'IQ==', timems: 12345, bv: 4 }]);
        const video = new VideoAbstract({ id: 44, software: 'e', level: 'c2_3_2', mode: '00', timems: 12345, bv: 4 });
        cy.mount(VideoAbstractDisplay, { props: { video }, global: { plugins: [i18n] } });
        cy.wait('@parsedVideoInfo').its('request.query.ids').should('eq', '44');
        cy.get('[data-cy=video-board-preview]').should('be.visible');
        cy.get('@parsedVideoInfo.all').should('have.length', 1);
        cy.get('@videoMetadata.all').should('have.length', 0);
    });
});
