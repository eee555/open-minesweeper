import App from './App.vue';

import $axios from '@/http';
import i18n from '@/i18n';
import { MiniGSCParticipant } from '@/utils/minigsc';
import { MS_Mode, MS_State } from '@/utils/ms_const';
import { VideoAbstract } from '@/utils/videoabstract';

function scoreArray(id: number, time: number, count: number, defaultTime: number): [number, number][] {
    return [[id, time], ...Array.from({ length: count - 1 }, (): [number, number] => [0, defaultTime])];
}

describe('<MiniGSCPersonalSummary />', () => {
    beforeEach(() => {
        cy.mockPlayerNameFallback();
    });

    it('updates live scores when uploaded videos arrive without changing official scores', () => {
        const participant = new MiniGSCParticipant({
            id: 701,
            user_id: 99,
            tournament_id: 7,
            bt_videos: scoreArray(9, 9000, 10, 10000),
            it_videos: scoreArray(10, 50000, 5, 60000),
            et_videos: scoreArray(11, 200000, 3, 240000),
        });
        const uploaded = new VideoAbstract({
            id: 1,
            level: 'b',
            mode: MS_Mode.Standard,
            timems: 5000,
            bv: 10,
            state: MS_State.Official,
            software: 'e',
        });

        cy.mount(App, {
            props: { videos: [], participant },
            global: {
                plugins: [i18n],
                config: { globalProperties: { $axios } },
            },
        });
        cy.get('[data-cy=minigsc-video-personal-summary] .el-table__body').extractTableData().should((rows) => {
            expect(rows[0][1]).to.equal('10.000');
        });

        cy.get<ComponentWrapper<typeof App>>('@vue').then((wrapper) => wrapper.setProps({ videos: [uploaded] }));
        cy.get('[data-cy=minigsc-video-personal-summary] .el-table__body').extractTableData().should((rows) => {
            expect(rows[0][1]).to.equal('5.000');
        });
        expect(participant.b1).to.equal(9000);
        expect(participant.bt_videos[0]).to.deep.equal([9, 9000]);
    });
});
