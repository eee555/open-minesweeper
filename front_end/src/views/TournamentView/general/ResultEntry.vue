<template>
    <details class="general-edit-rules" data-cy="general-column-rules">
        <summary>{{ t('local.columnRules') }}</summary>
        <p>{{ t('local.columnChanges') }}</p>
        <p>{{ t('local.columnLimits') }}</p>
    </details>
    <details class="general-edit-rules" data-cy="general-result-rules">
        <summary>{{ t('local.resultRules') }}</summary>
        <p>{{ t('local.resultTiming') }}</p>
        <p>{{ t('local.resultSaving') }}</p>
    </details>
    <details class="general-edit-rules" data-cy="general-award-rules">
        <summary>{{ t('local.awardRules') }}</summary>
        <p>{{ t('local.awardTiming') }}</p>
        <p>{{ t('local.awardFreeze') }}</p>
    </details>
    <div class="results-toolbar" data-cy="general-results-toolbar">
        <BaseButton class="result-view-toggle" :title="t('local.toggleView')" :aria-label="t('local.toggleView')" :aria-pressed="resultsView === 'json'" data-cy="general-results-view" @click="resultsView = resultsView === 'table' ? 'json' : 'table'">
            {{ resultsView === 'table' ? t('local.table') : 'JSON' }}
        </BaseButton>
        <div class="result-actions" data-cy="general-results-actions">
            <BaseButton v-if="editable" :disabled="operationsBlocked" @click="downloadTemplate">
                <i class="pi pi-download" />{{ t('local.template') }}
            </BaseButton>
            <template v-if="editable && !operationsBlocked">
                <BaseButton data-cy="general-results-import" @click="resultsFileInput?.click()">
                    <i class="pi pi-file-import" />{{ t('local.import') }}
                </BaseButton>
                <input ref="resultsFileInput" type="file" accept=".json,application/json" hidden :aria-label="t('local.import')" data-cy="general-results-file" @change="readFile">
            </template>
            <BaseButton v-if="editable" :disabled="operationsBlocked || !hasChanges" :loading="saving" data-cy="general-results-save" @click="saveAll">
                <template #icon>
                    <i class="pi pi-upload" />
                </template>{{ t('button.save') }}
            </BaseButton>
            <BaseButton v-if="finished" type="danger" :disabled="operationsBlocked" @click="prepareAward">
                {{ t('local.award') }}
            </BaseButton>
        </div>
    </div>
    <p v-if="invalidFile" role="alert" class="text-danger">
        {{ t('local.invalidFile') }}
    </p>
    <p v-if="invalidDraft" role="alert" class="text-danger">
        {{ t('local.invalidDraft') }}
    </p>
    <div class="result-panes" data-cy="general-result-panes">
        <section v-if="editable" class="result-pane" data-cy="general-results-draft">
            <h4>{{ t('local.draft') }}</h4>
            <ResultEditor v-if="resultsView === 'table'" v-model:columns="columnDraft" v-model:rows="draft" :disabled="operationsBlocked" :allow-results="normal" :weight="dataAvailable ? tournament.weight : undefined" :total-raw="draftTotal" />
            <ResultDisplay v-else mode="json" :rows="[]" :columns="columnDraft" :source="draftSource" />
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

import type { GeneralResultDraft } from './editor';
import ResultDisplay from './ResultDisplay.vue';
import ResultEditor from './ResultEditor.vue';
import Results from './Results.vue';

import BaseButton from '@/components/common/BaseButton.vue';
import { actionSuccessNotification, httpErrorNotification } from '@/components/Notifications';
import { awardGeneralTournament, fetchGeneralResults, saveGeneralResult } from '@/services/tournamentService';
import type { TournamentTask } from '@/services/tournamentService';
import { store } from '@/store';
import { sleep } from '@/utils';
import { globalNow } from '@/utils/datetime';
import { downloadBlob } from '@/utils/fileIO';
import type { GeneralParticipant } from '@/utils/generalParticipant';
import { parseGeneralResults } from '@/utils/generalTournament';
import type { GeneralColumn, GeneralIdentity, GeneralResultsFile } from '@/utils/generalTournament';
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
const persistedColumns = ref<GeneralColumn[]>([]);
const columnsChanged = computed(() => columnDraft.value.length !== persistedColumns.value.length || columnDraft.value.some((column, index) => {
    const saved = persistedColumns.value[index];
    return column.key !== saved.key || column.label !== saved.label || column.type !== saved.type;
}));
const draft = ref<GeneralResultDraft[]>([]);
const hasChanges = computed(() => columnsChanged.value || draft.value.some((row) => !row.saved));
const imported = ref(false);
const saving = ref(false);
const awarding = ref(false);
const operationsBlocked = computed(() => props.blocked || saving.value || awarding.value);
const resultsView = ref<'table' | 'json'>('table');
const resultsFileInput = useTemplateRef<HTMLInputElement>('resultsFileInput');
const invalidFile = ref(false);
const invalidDraft = ref(false);
const awardDialog = ref(false);
const draftSource = computed(() => JSON.stringify({ tournament_id: props.tournament.id, row_type: columnDraft.value, results: draft.value.map((row) => row.data) }, null, 2));
const savedSource = computed(() => JSON.stringify({ tournament_id: props.tournament.id, row_type: columns.value, results: results.value.map((row) => ({ ...identity(row), rank: row.rank ?? null, rank_score: row.rank_score, row_data: row.row_data })) }, null, 2));
const draftTotal = computed(() => {
    const scores = new Map(results.value.map((row) => [identityKey(row), row.rank_score]));
    for (const row of draft.value) scores.set(JSON.stringify(row.data.user_id === null ? [null, row.data.display_name] : [row.data.user_id]), row.data.rank_score);
    return [...scores.values()].reduce((sum, score) => sum + score, 0);
});
let generation = 0;
let lastSaveStarted = 0;
function identity(row: TournamentParticipant): GeneralIdentity {
    return row.user_id ? { user_id: row.user_id } : { user_id: null, display_name: row.display_name };
}
function identityKey(row: TournamentParticipant) {
    return JSON.stringify(row.user_id ? [row.user_id] : [null, row.display_name]);
}
function initializeDraft() {
    columnDraft.value = columns.value.map((column) => ({ ...column }));
    persistedColumns.value = columns.value.map((column) => ({ ...column }));
    const saved = new Map(results.value.map((row) => [identityKey(row), row]));
    const participants = new Map([...props.participants, ...results.value].map((row) => [identityKey(row), row]));
    const keys = new Set(columns.value.map((column) => column.key));
    draft.value = [...participants.values()].map((row, index) => {
        const previous = saved.get(identityKey(row));
        return { data: { ...identity(row), rank: previous?.rank ?? index + 1, rank_score: previous?.rank_score ?? 0, row_data: Object.fromEntries(Object.entries(previous?.row_data ?? {}).filter(([key]) => keys.has(key))) }, saved: true };
    });
    invalidDraft.value = false;
}
watch([columns, results, () => props.participants], () => {
    if (!hasChanges.value && !saving.value && !imported.value) initializeDraft();
}, { immediate: true });
function downloadTemplate() {
    downloadBlob(new Blob([draftSource.value], { type: 'application/json' }), `tournament-${props.tournament.id}-results.json`);
}
async function readFile(event: Event) {
    const input = event.target as HTMLInputElement;
    const file = input.files?.[0];
    if (!file || operationsBlocked.value) return;
    const request = generation;
    try {
        const document = parseGeneralResults(await file.text(), props.tournament.id);
        if (request !== generation) return;
        if (!normal.value && document.results.length) throw new Error('general.not_normal');
        columnDraft.value = document.row_type;
        draft.value = document.results.map((data) => ({ data, saved: false }));
        imported.value = true;
        invalidFile.value = false;
        invalidDraft.value = false;
    } catch {
        if (request === generation) invalidFile.value = true;
    } finally {
        input.value = '';
    }
}
async function saveAll() {
    if (operationsBlocked.value || !hasChanges.value) return;
    let document: GeneralResultsFile;
    try {
        document = parseGeneralResults(draftSource.value, props.tournament.id);
        if (!normal.value && draft.value.some((row) => !row.saved)) throw new Error('general.not_normal');
        invalidDraft.value = false;
    } catch {
        invalidDraft.value = true;
        return;
    }
    const request = generation;
    saving.value = true;
    try {
        if (columnsChanged.value) {
            await sleep(Math.max(0, 2000 - (Date.now() - lastSaveStarted)));
            if (request !== generation || props.blocked) return;
            lastSaveStarted = Date.now();
            await props.saveColumns(document.row_type);
            if (request !== generation) return;
            persistedColumns.value = document.row_type.map((column) => ({ ...column }));
        }
        for (const [index, row] of draft.value.entries()) {
            if (row.saved) continue;
            await sleep(Math.max(0, 2000 - (Date.now() - lastSaveStarted)));
            if (request !== generation || props.blocked) return;
            lastSaveStarted = Date.now();
            await saveGeneralResult(props.tournament.id, document.results[index]);
            if (request !== generation) return;
            row.saved = true;
        }
        if (request === generation) actionSuccessNotification();
    } catch (error) {
        if (request === generation) httpErrorNotification(error);
    } finally {
        if (request === generation) {
            await props.refresh();
            saving.value = false;
        }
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
        const task = await awardGeneralTournament(props.tournament.id);
        if (request !== generation) return;
        emit('task', task);
        awardDialog.value = false;
    } catch (error) {
        if (request === generation) httpErrorNotification(error);
    } finally {
        if (request === generation) awarding.value = false;
    }
}
watch([() => props.tournament.id, () => store.user.id, () => store.login_status], () => {
    generation += 1;
    imported.value = false;
    invalidFile.value = false;
    awardDialog.value = false;
    resultsView.value = 'table';
    saving.value = false;
    awarding.value = false;
    lastSaveStarted = 0;
    initializeDraft();
});
onScopeDispose(() => {
    generation += 1;
});
const i18nMessages = {
    'zh-cn': { local: {
        columnRules: '成绩列的修改规则',
        columnChanges: '列属性和成绩在同一草稿中编辑。改 key 会迁移当前草稿的数据；删列会清理草稿中的对应数据；改类型不自动转换，保存前须修正不符合新类型的值。未在草稿中的选手数据不会自动修改。',
        columnLimits: '最多 20 个自定义列；key 同场唯一，长度 1-32，只能含英文字母、数字和下划线，不能使用保留字段名；列标题最多 20 字，单元格文字最多 40 字。选手身份和计算出的比赛积分只读。',
        resultRules: '成绩录入与保存规则',
        resultTiming: '列属性在颁奖前可编辑；成绩仅审核通过后可保存。取消后冻结，颁奖任务等待或运行时暂停。整场结束前，读取已保存成绩须开启主办方提前取数。',
        resultSaving: 'JSON 必须包含 row_type 和 results。点击保存后，先提交有变化的列属性，再逐行保存修改或导入的成绩；失败时停止，重试跳过已成功的步骤。不自动创建参赛者。',
        awardRules: '颁奖与冻结规则',
        awardTiming: '整场结束后核对已保存成绩，再提交颁奖任务；最早一小时后执行，等待及运行期间不能继续修改。',
        awardFreeze: '未保存草稿不参与颁奖。颁奖后成绩和参赛者冻结；只有管理员可调整积分预算。',
        template: '下载 JSON 模板',
        import: '导入 JSON 成绩',
        draft: '编辑草稿',
        table: '表格',
        toggleView: '切换表格/JSON',
        invalidFile: 'JSON 格式、列属性、比赛 ID、选手身份或成绩不符合要求。',
        invalidDraft: '请检查列定义及单元格的值。',
        savedResults: '已保存成绩',
        award: '颁奖',
        awardConfirm: '仅使用下方已保存的成绩，未保存草稿不参与。颁奖后成绩和参赛者被冻结。',
    } },
    en: { local: {
        columnRules: 'Result column editing rules',
        columnChanges: 'Columns and results share one draft. Renaming a key moves its draft data; deleting a column removes its draft cells. Type changes do not convert values; fix incompatible cells before saving. Players omitted from the draft are not rewritten.',
        columnLimits: 'At most 20 custom columns. Keys use 1-32 ASCII letters, digits or underscores, must be unique and cannot be reserved. Labels allow 20 characters and cell text 40. Player identities and calculated points are read-only.',
        resultRules: 'Result entry and saving rules',
        resultTiming: 'Columns are editable before awards; results can be saved after approval. Cancellation freezes editing, and queued or running awards pause changes. Reading results before the tournament ends requires early host data access.',
        resultSaving: 'JSON must include row_type and results. Save submits changed column definitions first, then edited or imported results one row at a time. A failure stops the sequence; retrying skips successful steps. Players are not registered automatically.',
        awardRules: 'Award and freeze rules',
        awardTiming: 'Review saved results after the whole tournament ends, then request awards. Processing starts no earlier than one hour later; queued or running awards block changes.',
        awardFreeze: 'Unsaved drafts are excluded. Awards freeze results and participants; only administrators may change the point budget.',
        template: 'Download JSON template',
        import: 'Import JSON results',
        draft: 'Draft',
        table: 'Table',
        toggleView: 'Switch table/JSON',
        invalidFile: 'Invalid JSON, column definitions, tournament ID, participant identity or result data.',
        invalidDraft: 'Check the column definitions and cell values.',
        savedResults: 'Saved results',
        award: 'Award',
        awardConfirm: 'Only the saved results below will be used. Unsaved drafts are excluded. Results and participants are frozen after awarding.',
    } },
    es: { local: {
        columnRules: 'Reglas de las columnas de resultados',
        columnChanges: 'Columnas y resultados comparten un borrador. Cambiar una clave mueve sus datos; eliminar una columna borra sus celdas del borrador. Los tipos no convierten los valores: corrige las celdas incompatibles antes de guardar. No se modifican jugadores omitidos.',
        columnLimits: 'Como máximo 20 columnas. Claves únicas de 1-32 letras ASCII, números o guiones bajos, sin nombres reservados. Títulos de 20 caracteres y textos de celda de 40. Identidades y puntos calculados son de solo lectura.',
        resultRules: 'Reglas para guardar resultados',
        resultTiming: 'Las columnas se editan antes de premiar; los resultados se guardan tras la aprobación. La cancelación y las tareas de premios pendientes o en ejecución bloquean los cambios. Leer antes del cierre requiere acceso anticipado.',
        resultSaving: 'El JSON debe incluir row_type y results. Se guardan primero las columnas modificadas y después los resultados editados o importados, fila a fila. Un error detiene la secuencia; el reintento omite pasos ya completados. No se crean participantes.',
        awardRules: 'Reglas de premios y congelación',
        awardTiming: 'Revisa los resultados guardados tras finalizar todo el torneo y solicita los premios. Se ejecutan como mínimo una hora después; durante la espera y ejecución no se puede modificar.',
        awardFreeze: 'Los borradores no guardados no cuentan. Los premios congelan resultados y participantes; solo la administración modifica el presupuesto.',
        template: 'Descargar plantilla JSON',
        import: 'Importar resultados JSON',
        draft: 'Borrador',
        table: 'Tabla',
        toggleView: 'Cambiar tabla/JSON',
        invalidFile: 'JSON, columnas, ID del torneo, identidad o resultados no válidos.',
        invalidDraft: 'Revisa las columnas y los valores de las celdas.',
        savedResults: 'Resultados guardados',
        award: 'Premiar',
        awardConfirm: 'Solo se usarán los resultados guardados. Los borradores no cuentan. Resultados y participantes quedan congelados tras premiar.',
    } },
};
const { t } = useI18n({ messages: i18nMessages });
</script>

<style scoped>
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
