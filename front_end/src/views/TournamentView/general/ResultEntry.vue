<template>
    <form v-if="editable" class="general-column-editor" data-cy="general-column-editor" @submit.prevent="saveColumnDefinitions">
        <Columns v-model="columnDraft" :disabled="operationsBlocked || saving || awarding" />
        <p v-if="columnsError" class="text-danger" role="alert">
            {{ t('local.invalidColumns') }}
        </p>
        <BaseButton native-type="submit" data-cy="general-columns-save" :disabled="operationsBlocked || saving || awarding" :loading="columnsSaving">
            {{ t('local.saveColumns') }}
        </BaseButton>
    </form>
    <details class="general-edit-rules" data-cy="general-result-rules">
        <summary>{{ t('local.resultRules') }}</summary>
        <p>{{ t('local.resultTiming') }}</p>
        <p>{{ t('local.resultFields') }}</p>
        <p>{{ t('local.resultSaving') }}</p>
    </details>
    <details class="general-edit-rules" data-cy="general-award-rules">
        <summary>{{ t('local.awardRules') }}</summary>
        <p>{{ t('local.awardTiming') }}</p>
        <p>{{ t('local.awardFreeze') }}</p>
        <p>{{ t('local.awardPoints') }}</p>
    </details>
    <div class="results-toolbar" data-cy="general-results-toolbar">
        <BaseButton class="result-view-toggle" :title="t('local.toggleView')" :aria-label="t('local.toggleView')" :aria-pressed="resultsView === 'json'" data-cy="general-results-view" @click="resultsView = resultsView === 'table' ? 'json' : 'table'">
            {{ resultsView === 'table' ? t('local.table') : 'JSON' }}
        </BaseButton>
        <div class="result-actions" data-cy="general-results-actions">
            <BaseButton v-if="editable" :disabled="operationsBlocked" @click="downloadTemplate">
                <i class="pi pi-download" />{{ t('local.template') }}
            </BaseButton>
            <template v-if="normal && !operationsBlocked">
                <BaseButton data-cy="general-results-import" @click="resultsFileInput?.click()">
                    <i class="pi pi-file-import" />{{ t('local.import') }}
                </BaseButton>
                <input ref="resultsFileInput" type="file" accept=".json,application/json" hidden :aria-label="t('local.import')" data-cy="general-results-file" @change="readFile">
            </template>
            <BaseButton v-if="draft.length" :disabled="operationsBlocked || saving" :loading="saving" @click="saveImported">
                <template #icon>
                    <i class="pi pi-upload" />
                </template>
                {{ t('local.saveImported') }}
            </BaseButton>
            <BaseButton v-if="finished" type="danger" :disabled="operationsBlocked || saving" @click="prepareAward">
                {{ t('local.award') }}
            </BaseButton>
        </div>
    </div>
    <p v-if="invalidFile" role="alert" class="text-danger">
        {{ t('local.invalidFile') }}
    </p>
    <div class="result-panes" data-cy="general-result-panes">
        <section v-if="draftSource" class="result-pane" data-cy="general-import-preview">
            <h4>{{ t('local.importPreview') }}</h4>
            <ResultDisplay :mode="resultsView" :rows="draftRows" :columns="columns" :source="draftSource" />
        </section>
        <section v-if="dataAvailable" class="result-pane" data-cy="general-saved-results">
            <h4>{{ t('local.savedResults') }}</h4>
            <ResultDisplay :mode="resultsView" :rows="results" :columns="columns" :source="savedSource" :weight="tournament.weight" />
        </section>
    </div>
    <ElDialog v-if="awardDialog" v-model="awardDialog" :title="t('local.award')" width="min(1000px, 95vw)">
        <p>{{ t('local.awardConfirm') }}</p>
        <Results :rows="results" :columns="columns" :weight="tournament.weight" />
        <template #footer>
            <BaseButton @click="awardDialog = false">
                {{ t('button.cancel') }}
            </BaseButton><BaseButton type="danger" :loading="awarding" @click="award">
                {{ t('button.confirm') }}
            </BaseButton>
        </template>
    </ElDialog>
</template>

<script setup lang="ts">
import './edit-rules.css';
import { ElDialog } from 'element-plus';
import { computed, onScopeDispose, ref, useTemplateRef, watch } from 'vue';
import type { PropType } from 'vue';
import { useI18n } from 'vue-i18n';

import Columns from './Columns.vue';
import ResultDisplay from './ResultDisplay.vue';
import Results from './Results.vue';

import BaseButton from '@/components/common/BaseButton.vue';
import { httpErrorNotification } from '@/components/Notifications';
import { awardGeneralTournament, fetchGeneralResults, saveGeneralResult } from '@/services/tournamentService';
import type { TournamentTask } from '@/services/tournamentService';
import { store } from '@/store';
import { sleep } from '@/utils';
import { globalNow } from '@/utils/datetime';
import { downloadBlob } from '@/utils/fileIO';
import { GeneralParticipant } from '@/utils/generalParticipant';
import { parseGeneralResults, validateGeneralColumns } from '@/utils/generalTournament';
import type { GeneralColumn, GeneralResultInput } from '@/utils/generalTournament';
import { TournamentState } from '@/utils/ms_const';
import { Tournament } from '@/utils/tournaments';
import type { TournamentParticipant } from '@/utils/tournaments';

const props = defineProps({
    tournament: { type: Tournament, required: true },
    participants: { type: Array as PropType<TournamentParticipant[]>, required: true },
    blocked: { type: Boolean, default: false },
    refresh: { type: Function as PropType<() => Promise<void>>, required: true },
    saveColumns: { type: Function as PropType<(columns: GeneralColumn[]) => Promise<void>>, required: true },
});
const emit = defineEmits<{ task: [task: TournamentTask] }>();
const results = defineModel('results', { type: Array as PropType<GeneralParticipant[]>, required: true });
const state = computed(() => props.tournament.getDisplayState(globalNow.value));
const normal = computed(() => props.tournament.state === TournamentState.Normal);
const editable = computed(() => normal.value || state.value === TournamentState.Pending);
const finished = computed(() => state.value === TournamentState.Finished);
const dataAvailable = computed(() => props.tournament.state === TournamentState.Awarded || (normal.value && (props.tournament.live_update || finished.value)));
const columns = computed(() => props.tournament.generalData?.row_type ?? []);
const columnDraft = ref<GeneralColumn[]>([]);
const columnsSaving = ref(false);
const columnsError = ref(false);
const operationsBlocked = computed(() => props.blocked || columnsSaving.value);
const resultsFileInput = useTemplateRef<HTMLInputElement>('resultsFileInput');
const draft = ref<{ data: GeneralResultInput; saved: boolean }[]>([]);
const draftSource = ref('');
const resultsView = ref<'table' | 'json'>('table');
const draftRows = computed(() => draft.value.map((row, index) => new GeneralParticipant({ ...row.data, user_id: row.data.user_id ?? 0, id: index + 1 })));
const savedSource = computed(() => JSON.stringify({
    tournament_id: props.tournament.id,
    results: results.value.map((row) => ({
        ...row.user_id ? { user_id: row.user_id } : { user_id: null, display_name: row.display_name },
        rank: row.rank ?? null,
        rank_score: row.rank_score,
        row_data: row.row_data,
    })),
}, null, 2));
const invalidFile = ref(false);
const saving = ref(false);
const awardDialog = ref(false);
const awarding = ref(false);
let generation = 0;
let lastSaveStarted = 0;

watch(columns, (value) => {
    columnDraft.value = value.map((column) => ({ ...column }));
    columnsError.value = false;
}, { immediate: true });
async function saveColumnDefinitions() {
    if (operationsBlocked.value || saving.value || awarding.value) return;
    columnsError.value = false;
    try {
        validateGeneralColumns(columnDraft.value);
    } catch {
        columnsError.value = true;
        return;
    }
    const request = generation;
    columnsSaving.value = true;
    try {
        await props.saveColumns(columnDraft.value.map((column) => ({ ...column })));
        if (request === generation) resetImport();
    } catch (error) {
        if (request === generation) httpErrorNotification(error);
    } finally {
        if (request === generation) columnsSaving.value = false;
    }
}
function downloadTemplate() {
    const rows = props.participants.map((participant, index) => {
        const saved = results.value.find((row) => row.id === participant.id);
        const identity = participant.user_id ? { user_id: participant.user_id } : { user_id: null, display_name: participant.display_name };
        return { ...identity, rank: saved?.rank ?? index + 1, rank_score: saved?.rank_score ?? 0, row_data: Object.fromEntries(columns.value.map((column) => [column.key, saved?.row_data[column.key] ?? null])) };
    });
    downloadBlob(new Blob([JSON.stringify({ tournament_id: props.tournament.id, results: rows }, null, 2)], { type: 'application/json' }), `tournament-${props.tournament.id}-results.json`);
}
function resetImport() {
    draft.value = [];
    draftSource.value = '';
    invalidFile.value = false;
}
async function readFile(event: Event) {
    const input = event.target as HTMLInputElement;
    const file = input.files?.[0];
    if (!file) return;
    const request = generation;
    resetImport();
    try {
        const text = await file.text();
        if (request !== generation) return;
        draft.value = parseGeneralResults(text, props.tournament.id, columns.value).map((data) => ({ data, saved: false }));
        draftSource.value = text;
    } catch {
        if (request === generation) invalidFile.value = true;
    } finally {
        input.value = '';
    }
}
async function saveImported() {
    if (saving.value || operationsBlocked.value) return;
    const request = generation;
    saving.value = true;
    try {
        for (const row of draft.value) {
            if (row.saved) continue;
            await sleep(Math.max(0, 2000 - (Date.now() - lastSaveStarted)));
            if (request !== generation) return;
            try {
                lastSaveStarted = Date.now();
                await saveGeneralResult(props.tournament.id, row.data);
                if (request !== generation) return;
                row.saved = true;
            } catch (error) {
                if (request === generation) httpErrorNotification(error);
                break;
            }
        }
        if (request === generation) await props.refresh();
    } finally {
        if (request === generation) saving.value = false;
    }
}
async function prepareAward() {
    const request = generation;
    try {
        const rows = await fetchGeneralResults(props.tournament.id);
        if (request !== generation) return;
        results.value = rows;
        awardDialog.value = true;
    } catch (error) {
        if (request === generation) httpErrorNotification(error);
    }
}
async function award() {
    awarding.value = true;
    const request = generation;
    try {
        const result = await awardGeneralTournament(props.tournament.id);
        if (request !== generation) return;
        emit('task', result);
        awardDialog.value = false;
    } catch (error) {
        if (request === generation) httpErrorNotification(error);
    } finally {
        if (request === generation) awarding.value = false;
    }
}
watch([() => props.tournament.id, () => store.user.id, () => store.login_status], () => {
    generation += 1;
    resetImport();
    awardDialog.value = false;
    resultsView.value = 'table';
    saving.value = false;
    awarding.value = false;
    columnsSaving.value = false;
    lastSaveStarted = 0;
});
onScopeDispose(() => {
    generation += 1;
});
const i18nMessages = {
    'zh-cn': { local: {
        saveColumns: '保存列定义',
        invalidColumns: '请检查列定义。',
        resultRules: '成绩录入与保存规则',
        resultTiming: '审核通过后、颁奖前可保存已有参赛者的成绩，取消后冻结，颁奖任务等待或运行时暂停。整场结束前，只有开启主办方提前取数才能读取已保存成绩。',
        resultFields: '成绩文件只更新已有参赛者，不自动报名。名次、原始分及自定义成绩须完整提交，每次保存替换该选手的这三个字段。名次与原始分独立，名次允许并列及跳号。',
        resultSaving: '导入内容是未提交的草稿，不会自动保存。文件中遗漏的选手不会被删除或清空；失败时暂停，重试跳过本次已成功保存的行。',
        awardRules: '颁奖与冻结规则',
        awardTiming: '仅未颁奖且未取消的比赛可在整场结束后颁奖，颁奖前按当前列定义核验已提交成绩。主办方核对已保存成绩后提交后台任务；任务等待或运行时，配置、成绩和参赛者变更暂停。',
        awardFreeze: '颁奖只使用已保存成绩，未保存的导入草稿不参与。颁奖成功后配置、成绩及参赛者冻结，不能再修改或取消资格；积分预算仍只有管理员可调整。',
        awardPoints: '站外参赛者参与积分份额计算，但不向账号入账。空比赛或全场原始分为零时也可颁奖，但不发积分。',
        template: '下载 JSON 模板',
        import: '导入 JSON 成绩',
        importPreview: '导入预览',
        table: '表格',
        toggleView: '切换表格/JSON',
        saveImported: '保存导入成绩',
        invalidFile: 'JSON 格式、比赛 ID、选手身份或成绩不符合当前定义。',
        savedResults: '已保存成绩',
        award: '颁奖',
        awardConfirm: '仅使用下方已保存的成绩发放积分，未保存的导入内容不参与。颁奖后成绩和参赛者被冻结。',
    } },
    en: { local: {
        saveColumns: 'Save column definitions',
        invalidColumns: 'Check the column definitions.',
        resultRules: 'Result entry and saving rules',
        resultTiming: 'Existing participants can receive results after approval and before awards. Cancellation freezes results; a queued or running award task pauses changes. Reading saved results before the tournament ends requires early host data access.',
        resultFields: 'Result files update existing participants only; they do not register players. Each save fully replaces rank, raw score and custom result data for one player. Rank and raw score are independent; ties and rank gaps are allowed.',
        resultSaving: 'Imports are unsaved drafts, not automatic saves. Omitted players are not deleted or cleared. A failure pauses saving; retrying skips rows already saved in that import.',
        awardRules: 'Award and freeze rules',
        awardTiming: 'Awards are available only after the whole tournament ends, provided it has not been awarded or cancelled; submitted results are checked against the current column definitions. The host checks saved results before submitting a background task; queued or running tasks pause configuration, result and participant changes.',
        awardFreeze: 'Awards use saved results only, excluding unsaved imports. Successful awards freeze configuration, results and participants; edits and disqualification are no longer available. Only administrators can change the point budget.',
        awardPoints: 'External participants consume a point share without account credit. Empty tournaments or a zero total raw score may still be awarded without distributing points.',
        template: 'Download JSON template',
        import: 'Import JSON results',
        importPreview: 'Import preview',
        table: 'Table',
        toggleView: 'Switch table/JSON',
        saveImported: 'Save imported results',
        invalidFile: 'Invalid JSON, tournament ID, participant identity or result data.',
        savedResults: 'Saved results',
        award: 'Award',
        awardConfirm: 'Only the saved results below will be used. Unsaved imports are excluded. Results and participants are frozen after awarding.',
    } },
    es: { local: {
        saveColumns: 'Guardar definición de columnas',
        invalidColumns: 'Revisa las definiciones de columnas.',
        resultRules: 'Reglas para introducir y guardar resultados',
        resultTiming: 'Se pueden guardar resultados de participantes existentes desde la aprobación hasta premiar. La cancelación los congela; una tarea de premios pendiente o en ejecución pausa los cambios. Leer resultados antes del cierre requiere acceso anticipado del organizador.',
        resultFields: 'Los archivos solo actualizan participantes existentes; no inscriben jugadores. Cada guardado sustituye puesto, puntuación original y datos personalizados de un jugador. Puesto y puntuación son independientes; se permiten empates y saltos.',
        resultSaving: 'La importación es un borrador sin guardar. Los jugadores ausentes del archivo no se borran ni se vacían. Un error pausa el guardado; el reintento omite las filas ya guardadas de esa importación.',
        awardRules: 'Reglas de premios y congelación',
        awardTiming: 'Solo se puede premiar al terminar todo el torneo, si aún no se ha premiado ni cancelado; los resultados enviados se validan con las columnas actuales. El organizador revisa los resultados guardados antes de enviar una tarea; mientras esté pendiente o en ejecución se pausan cambios de configuración, resultados y participantes.',
        awardFreeze: 'Los premios usan solo resultados guardados, sin borradores importados. Tras premiar se congelan configuración, resultados y participantes; no se permiten modificaciones ni descalificaciones. Solo la administración cambia el presupuesto de puntos.',
        awardPoints: 'Los participantes externos ocupan una parte de los puntos sin recibirlos en una cuenta. Un torneo vacío o con puntuación total cero puede premiarse sin repartir puntos.',
        template: 'Descargar plantilla JSON',
        import: 'Importar resultados JSON',
        importPreview: 'Vista previa de la importación',
        table: 'Tabla',
        toggleView: 'Cambiar tabla/JSON',
        saveImported: 'Guardar resultados importados',
        invalidFile: 'JSON, ID del torneo, identidad o resultados no válidos.',
        savedResults: 'Resultados guardados',
        award: 'Premiar',
        awardConfirm: 'Solo se usarán los resultados guardados de abajo. Las importaciones sin guardar se excluyen. Resultados y participantes quedan congelados tras premiar.',
    } },
};
const { t } = useI18n({ messages: i18nMessages });
</script>

<style scoped>
.general-column-editor {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    gap: 0.5rem;
    justify-items: start;
    margin-bottom: 1rem;
}
.general-column-editor :deep(.base-table-wrap) {
    width: 100%;
}
.results-toolbar, .result-actions {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 0.5rem;
}
.results-toolbar {
    margin-block: 0.75rem;
}
.result-view-toggle {
    flex-shrink: 0;
    width: 5rem;
}
.result-actions {
    justify-content: flex-end;
    margin-inline-start: auto;
}
.result-panes {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(min(100%, 24rem), 1fr));
    align-items: start;
    gap: 1rem;
}
.result-pane {
    min-width: 0;
}
.result-pane h4 {
    margin: 0 0 0.5rem;
}
</style>
