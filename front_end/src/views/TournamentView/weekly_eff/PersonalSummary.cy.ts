import PersonalSummary from './PersonalSummary.vue';

import i18n from '@/i18n';
import { MS_Mode, MS_State } from '@/utils/ms_const';
import { VideoAbstract } from '@/utils/videoabstract';

function video(id: number, level: 'i' | 'e', timems: number): VideoAbstract {
    return new VideoAbstract({ id, level, timems, cl: 4, bv: 8, mode: MS_Mode.Standard, state: MS_State.Official, software: 'e' });
}

function cellTexts(index: number) {
    return cy.get('.cell-list').eq(index).find('.cell').then(($cells) => {
        return Array.from($cells).map((cell) => cell.textContent?.replace(/\s+/g, ' ').trim() ?? '');
    });
}

describe('<Efficiency Weekly PersonalSummary />', () => {
    it('reuses the weekly summary layout with efficiency scores and excludes invalid videos', () => {
        const rejected = video(3, 'i', 1);
        rejected.state = MS_State.Frozen;
        cy.mount(PersonalSummary, {
            props: { videos: [video(1, 'i', 90000), video(2, 'e', 180000), rejected] },
            global: { plugins: [i18n] },
        });
        cy.get('body').should('contain.text', 'Sum: 547.500').and('contain.text', 'Expert: 285.000').and('contain.text', 'Intermediate: 262.500');
        cellTexts(0).should('deep.equal', ['45.000', '240']);
        cellTexts(1).should('deep.equal', ['22.500', '60', '60', '60', '60']);
    });
});
