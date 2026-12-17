import { defineComponent, h } from 'vue';

import VideoPreviewLink from './VideoPreviewLink.vue';

import { videoDescriptionStore } from '@/components/VideoList/columnStore';
import { defaultVideoDescription } from '@/components/VideoList/presets';
import i18n from '@/i18n';
import { videoplayerstore } from '@/store';
import { local } from '@/store/local';
import type { MS_Software } from '@/utils/ms_const';
import { VideoAbstract } from '@/utils/videoabstract';
import { mockVideoInfo } from '@cy/support/videoInfo';

function mountLink(id: number | null | undefined, software?: MS_Software, showTooltip = true) {
    const video = software !== undefined && id != null && id > 0 ? new VideoAbstract({ id, software, level: 'b', mode: '00', timems: 12345, bv: 4, state: 'c', board: null }) : undefined;
    cy.mount(defineComponent({
        expose: [],
        render: () => h(VideoPreviewLink, { id, software, video, showTooltip }, () => '12.345'),
    }), { global: { plugins: [i18n] } });
}

function mountLinkInText(id: number, software?: MS_Software) {
    const video = software !== undefined ? new VideoAbstract({ id, software, level: 'b', mode: '00', timems: 12345, bv: 4, state: 'c', board: null }) : undefined;
    cy.mount(defineComponent({
        expose: [],
        render: () => h('p', { 'data-cy': 'sentence' }, [
            'before ',
            h(VideoPreviewLink, { id, software, video }, () => '12.345'),
            ' after',
        ]),
    }), { global: { plugins: [i18n] } });
}

function expectLinkOnTextBaseline() {
    cy.get('[data-cy=sentence]').should(($sentence) => {
        const [root] = $sentence.toArray();
        const link = root.querySelector('.video-preview-link');
        let plain: Text | undefined;
        for (const node of Array.from(root.childNodes)) {
            if (node.nodeType === Node.TEXT_NODE && (node.textContent ?? '').trim()) {
                plain = node as Text;
                break;
            }
        }
        let linkText: Text | undefined;
        if (link !== null) {
            for (const node of Array.from(link.childNodes)) {
                if (node.nodeType === Node.TEXT_NODE && (node.textContent ?? '').trim()) linkText = node as Text;
            }
        }
        if (plain === undefined || linkText === undefined) throw new Error('缺少可比较的文字');
        const plainRange = document.createRange();
        plainRange.selectNodeContents(plain);
        const linkRange = document.createRange();
        linkRange.selectNodeContents(linkText);
        const offset = Math.abs(plainRange.getBoundingClientRect().bottom - linkRange.getBoundingClientRect().bottom);
        expect(offset, '链接文字与普通文字的基线偏移').to.be.lessThan(2);
    });
}

describe('<VideoPreviewLink />', () => {
    beforeEach(() => {
        videoplayerstore.visible = false;
        videoDescriptionStore.columns.value = defaultVideoDescription();
    });

    afterEach(() => {
        videoplayerstore.visible = false;
        Reflect.deleteProperty(local.value, 'tooltip_show');
    });

    it('aligns with surrounding text on the same baseline', () => {
        mountLinkInText(43, 'r');
        cy.get('.video-preview-link').should('have.css', 'vertical-align', 'baseline');
        expectLinkOnTextBaseline();
    });

    it('keeps the baseline when the software icon is loaded from the API', () => {
        mockVideoInfo([{ id: 91002, software: 'e' }]);
        mountLinkInText(91002);
        cy.get('.video-preview-software').should('be.visible');
        expectLinkOnTextBaseline();
    });

    it('keeps the non-interactive placeholder on the same baseline', () => {
        mountLinkInText(0);
        cy.get('.video-preview-placeholder').should('have.css', 'vertical-align', 'baseline');
    });

    it('opens the existing player by keyboard without navigating away', () => {
        mockVideoInfo([{ id: 42, software: 'e' }], 'software');
        mountLink(42);

        cy.get('.video-preview-link').should('have.attr', 'href', '#/video/42').focus();
        cy.realPress('Enter');
        cy.wait('@parsedVideoInfo').its('request.query.ids').should('eq', '42');
        cy.wrap(videoplayerstore).its('visible').should('eq', true);
        cy.wrap(videoplayerstore).its('id').should('eq', 42);
        cy.wrap(videoplayerstore).its('url').should('include', '/api/video/preview?id=42');
        cy.location('hash').should('not.eq', '#/video/42');
        cy.get('@software.all').should('have.length', 0);
        cy.get('@parsedVideoInfo.all').should('have.length', 1);
    });

    it('opens the preview once on an ordinary click and reuses a supplied video without downloading it', () => {
        mockVideoInfo([{ id: 42, software: 'e' }], 'software');
        mountLink(43, 'r');
        const parentClick = cy.spy().as('parentClick');
        cy.get('.video-preview-link').then(($link) => {
            $link[0].parentElement?.addEventListener('click', () => {
                parentClick();
            });
        }).click();

        cy.wrap(videoplayerstore).its('visible').should('eq', true);
        cy.wrap(videoplayerstore).its('url').should('include', '/api/video/preview?id=43');
        cy.location('hash').should('not.eq', '#/video/43');
        cy.get('@software.all').should('have.length', 0);
        cy.get('@parsedVideoInfo.all').should('have.length', 0);
        cy.get('@parentClick').should('not.have.been.called');
    });

    it('loads the software icon and renders a single summary on hover without opening the player', () => {
        mockVideoInfo([{ id: 42, software: 'a', timems: 12345, bv: 4 }]);
        mountLink(42);
        cy.get('.video-preview-link .video-preview-software').should('be.visible').and('have.attr', 'title', i18n.global.t('software.a'));
        cy.get('.descriptions').should('not.exist');
        cy.get('.video-preview-link').trigger('mouseenter');
        cy.get('[role=tooltip]:visible').should('have.length', 1).and('contain.text', '12.345');
        cy.get('[role=tooltip]:visible .descriptions dd').first().should('have.text', '—');
        cy.wrap(videoplayerstore).its('visible').should('eq', false);
        cy.get('.video-preview-link').trigger('mouseleave');
        cy.get('[role=tooltip]:visible').should('not.exist');
        cy.get('@videoMetadata.all').should('have.length', 0);
        cy.get('@parsedVideoInfo.all').should('have.length', 1);
    });

    it('shows the summary and software name even when a retired help preference is disabled', () => {
        Reflect.set(local.value, 'tooltip_show', false);
        mountLink(43, 'r');

        cy.get('.video-preview-software').should('have.attr', 'title', i18n.global.t('software.r'));
        cy.get('.video-preview-link').trigger('mouseenter');
        cy.get('[role=tooltip]:visible').should('have.length', 1).and('contain.text', '12.345');
        cy.wrap(videoplayerstore).its('visible').should('eq', false);
        cy.get('.video-preview-link').trigger('mouseleave');
        cy.get('[role=tooltip]:visible').should('not.exist');
    });

    it('keeps the per-link summary opt-out', () => {
        mountLink(43, 'r', false);

        cy.get('.video-preview-link').trigger('mouseenter');
        cy.get('[role=tooltip]:visible').should('not.exist');
        cy.get('.descriptions').should('not.exist');
    });

    it('discards late data after the linked video changes', () => {
        mockVideoInfo([{ id: 42, software: 'a' }, { id: 43, software: 'r' }]);
        const lateResponse = Promise.withResolvers<undefined>();
        let requested = false;
        cy.intercept('GET', '**/api/video/staticdetailbatch*', (request) => {
            requested = true;
            // Keep the shared fixture response intact and hold the old video until the link changes.
            if (String(request.query.ids).split(',').includes('42')) {
                request.on('before:response', () => lateResponse.promise);
            }
        });
        const Link = defineComponent({
            props: { id: { type: Number, default: 42 } },
            setup: (props) => () => h(VideoPreviewLink, { id: props.id }, () => '12.345'),
        });
        cy.mount(Link, { global: { plugins: [i18n] } });
        cy.wrap(null).should(() => {
            expect(requested).to.equal(true);
        });
        cy.get<ComponentWrapper<typeof Link>>('@vue').then((wrapper) => wrapper.setProps({ id: 43 }));
        cy.get('.video-preview-link').should('have.attr', 'href', '#/video/43');
        cy.then(() => {
            lateResponse.resolve(undefined);
        });
        cy.get('.video-preview-software').should('have.attr', 'title', i18n.global.t('software.r'));
        cy.get('@videoMetadata.all').should('have.length', 0);
    });

    for (const options of [{ ctrlKey: true }, { metaKey: true }, { shiftKey: true }, { altKey: true }, { button: 1 }]) {
        it(`preserves native navigation for ${JSON.stringify(options)} without opening the preview`, () => {
            mountLink(42, 'e');
            const parentClick = cy.spy().as('parentClick');
            cy.get('.video-preview-link').then(($link) => {
                const [link] = $link;
                const handleParentClick = () => {
                    parentClick();
                };
                link.parentElement?.addEventListener('click', handleParentClick);
                link.parentElement?.addEventListener('auxclick', handleParentClick);
                // Observe the component's handling, then prevent browser navigation in this test.
                link.addEventListener(options.button === 1 ? 'auxclick' : 'click', (event) => {
                    expect(event.defaultPrevented).to.equal(false);
                    event.preventDefault();
                }, { once: true });
                link.dispatchEvent(new MouseEvent(options.button === 1 ? 'auxclick' : 'click', { bubbles: true, cancelable: true, ...options }));
            });
            cy.wrap(videoplayerstore).its('visible').should('eq', false);
            cy.get('@parentClick').should('not.have.been.called');
        });
    }

    for (const id of [undefined, null, 0, -1]) {
        it(`renders a non-interactive placeholder for ID ${id}`, () => {
            mountLink(id);
            cy.contains('span', '--').should('be.visible');
            cy.get('.video-preview-link').should('not.exist');
            cy.wrap(videoplayerstore).its('visible').should('eq', false);
        });
    }
});
