<template>
    <p v-if="!isStaff">
        {{ t('local.staffOnly') }}
    </p>
    <div v-else class="staff-medals">
        <form class="player-form" @submit.prevent="loadPlayer()">
            <label>
                {{ t('common.prop.userId') }}
                <ElInputNumber v-model="userId" :min="1" :precision="0" :controls="false" :disabled="saving" :aria-label="t('common.prop.userId')" />
            </label>
            <BaseButton native-type="submit" :disabled="!validUser || saving" :loading="loading">
                {{ t('local.reload') }}
            </BaseButton>
        </form>
        <p v-if="catalogError" role="alert">
            {{ t('local.catalogFailed') }}
            <BaseButton @click="loadCatalog">
                {{ t('local.reload') }}
            </BaseButton>
        </p>
        <p v-if="error" role="alert">
            {{ error }}
        </p>
        <output v-if="notice" aria-live="polite">{{ notice }}</output>
        <template v-if="player">
            <p class="player-label">
                {{ player.username }} (#{{ player.user_id }})
            </p>
            <form class="override-form" @submit.prevent="save">
                <label>
                    {{ t('local.medal') }}
                    <ElSelect v-model="code" filterable :disabled="saving" :aria-label="t('local.medal')">
                        <ElOption v-for="option in medalOptions" :key="option.code" :value="option.code" :label="option.label" />
                    </ElSelect>
                </label>
                <label>
                    {{ t('local.scope') }}
                    <ElInput v-model="scope" :disabled="saving || !canEditScope" :aria-label="t('local.scope')" />
                </label>
                <p class="help">
                    {{ t('local.scopeHelp') }}
                </p>
                <label>
                    {{ t('local.action') }}
                    <select v-model="mode" class="base-select" :disabled="saving" :aria-label="t('local.action')">
                        <option value="grant" :disabled="!definition?.active">{{ t('local.grant') }}</option>
                        <option value="revoke" :disabled="!definition">{{ t('local.revoke') }}</option>
                        <option v-if="definition?.manual_only !== true" value="auto" :disabled="!currentOverride">{{ t('local.auto') }}</option>
                    </select>
                </label>
                <p class="help">
                    {{ t(definition?.manual_only === true ? (mode === 'grant' ? 'local.manualGrantHelp' : 'local.manualRevokeHelp') : `local.${mode}Help`) }}
                </p>
                <template v-if="mode === 'grant'">
                    <label>
                        {{ t('local.stage') }}
                        <select v-model="stage" class="base-select" :disabled="saving" :aria-label="t('local.stage')">
                            <option disabled :value="undefined">{{ t('local.selectStage') }}</option>
                            <option v-for="threshold in stages" :key="threshold" :value="threshold">{{ stageLabel(code, threshold) }}</option>
                        </select>
                    </label>
                    <label>
                        {{ t('local.grantedOn') }}
                        <input v-model="grantedOn" type="date" :disabled="saving" required>
                    </label>
                </template>
                <label>
                    {{ t('local.reason') }}
                    <ElInput v-model="reason" type="textarea" :disabled="saving" :aria-label="t('local.reason')" />
                </label>
                <BaseButton native-type="submit" :disabled="!canSave" :loading="saving">
                    {{ t('local.apply') }}
                </BaseButton>
            </form>

            <h3>{{ t('local.overrides') }}</h3>
            <BaseTable :empty="!player.overrides.length" :empty-text="t('local.none')" :column-count="6" data-cy="overrides">
                <template #head>
                    <tr><th>{{ t('local.medal') }}</th><th>{{ t('local.scope') }}</th><th>{{ t('local.action') }}</th><th>{{ t('local.stage') }}</th><th>{{ t('local.reason') }}</th><th>{{ t('local.auto') }}</th></tr>
                </template>
                <tr v-for="item in player.overrides" :key="item.id">
                    <td>{{ definitionLabel(item.definition_code) }}</td><td>{{ item.scope_key || '—' }}</td><td>{{ t(`local.${item.mode}`) }}</td><td>{{ stageLabel(item.definition_code, item.stage) }}</td><td>{{ item.reason }}</td>
                    <td>
                        <BaseButton v-if="!catalog.some((entry) => entry.code === item.definition_code && entry.manual_only === true)" :disabled="saving" @click="prepareAuto(item)">
                            {{ t('local.auto') }}
                        </BaseButton>
                    </td>
                </tr>
            </BaseTable>
            <h3>{{ t('local.grants') }}</h3>
            <BaseTable :empty="!player.grants.length" :empty-text="t('local.none')" :column-count="6" data-cy="grants">
                <template #head>
                    <tr><th>{{ t('local.medal') }}</th><th>{{ t('local.scope') }}</th><th>{{ t('local.stage') }}</th><th>{{ t('local.grantedOn') }}</th><th>{{ t('local.revokedAt') }}</th><th>{{ t('local.reason') }}</th></tr>
                </template>
                <tr v-for="item in player.grants" :key="item.id">
                    <td>{{ definitionLabel(item.definition_code) }}</td><td>{{ item.scope_key || '—' }}</td><td>{{ stageLabel(item.definition_code, item.stage) }}</td><td>{{ item.granted_at }}</td><td>{{ item.revoked_at || '—' }}</td><td>{{ item.revoke_reason }}</td>
                </tr>
            </BaseTable>
            <h3>{{ t('local.history') }}</h3>
            <BaseTable :empty="!player.history.length" :empty-text="t('local.none')" :column-count="7" data-cy="history">
                <template #head>
                    <tr><th>{{ t('local.medal') }}</th><th>{{ t('local.scope') }}</th><th>{{ t('local.action') }}</th><th>{{ t('local.stage') }}</th><th>{{ t('local.reason') }}</th><th>{{ t('local.actor') }}</th><th>{{ t('local.date') }}</th></tr>
                </template>
                <tr v-for="item in player.history" :key="item.id">
                    <td>{{ definitionLabel(item.definition_code) }}</td><td>{{ item.scope_key || '—' }}</td><td>{{ t(`local.${item.action}`) }}</td><td>{{ stageLabel(item.definition_code, item.stage) }}</td><td>{{ item.reason }}</td><td>{{ item.actor_id ?? '—' }}</td><td>{{ item.created_at }}</td>
                </tr>
            </BaseTable>
        </template>
    </div>
</template>

<script setup lang="ts">
import '@/styles/vendors/element-plus-select.css';
import { ElInput, ElInputNumber, ElOption, ElSelect } from 'element-plus';
import { computed, onActivated, onDeactivated, onUnmounted, ref, watch } from 'vue';
import { useI18n } from 'vue-i18n';

import BaseButton from '@/components/common/BaseButton.vue';
import BaseTable from '@/components/common/BaseTable.vue';
import { medalSeriesLabel, medalStageLabel, refreshPlayerMedals } from '@/services/medalService';
import type { MedalOverrideInput, MedalOverrideMode, StaffMedalDefinition, StaffMedalOverride, StaffPlayerMedals } from '@/services/staffMedalService';
import { fetchStaffMedalCatalog, fetchStaffPlayerMedals, setMedalOverride, staffMedalAllowsScope, staffMedalStages, validMedalOverride } from '@/services/staffMedalService';
import { store } from '@/store';

const userId = ref<number>();
const catalog = ref<StaffMedalDefinition[]>([]);
const catalogLoaded = ref(false);
const catalogError = ref(false);
const player = ref<StaffPlayerMedals | null>(null);
const code = ref('');
const scope = ref('');
const mode = ref<MedalOverrideMode>('grant');
const stage = ref<number>();
const grantedOn = ref('');
const reason = ref('');
const error = ref('');
const notice = ref('');
const loading = ref(false);
const saving = ref(false);
const viewing = ref(true);
const isStaff = computed(() => store.user.is_staff);
const validUser = computed(() => userId.value !== undefined && Number.isSafeInteger(userId.value) && userId.value > 0);
const definition = computed(() => catalog.value.find((item) => item.code === code.value));
const stages = computed(() => (definition.value ? staffMedalStages(definition.value) : []));
const currentOverride = computed(() => player.value?.overrides.find((item) => item.definition_code === code.value && item.scope_key === scope.value.trim()));
const currentGrant = computed(() => player.value?.grants.find((item) => item.definition_code === code.value && item.scope_key === scope.value.trim()));
const canEditScope = computed(() => {
    if (mode.value === 'auto' || !definition.value || staffMedalAllowsScope(definition.value)) return true;
    if (mode.value !== 'revoke') return false;
    return [...player.value?.grants ?? [], ...player.value?.overrides ?? []].some((item) => item.definition_code === code.value && item.scope_key !== '');
});
const medalOptions = computed(() => [...new Set([
    ...catalog.value.map((item) => item.code),
    ...player.value?.overrides.map((item) => item.definition_code) ?? [],
    ...player.value?.grants.map((item) => item.definition_code) ?? [],
])].map((itemCode) => ({ code: itemCode, label: definitionLabel(itemCode) })));
const input = computed<MedalOverrideInput>(() => ({
    user_id: userId.value ?? 0,
    code: code.value,
    scope_key: scope.value.trim(),
    mode: mode.value,
    reason: reason.value.trim(),
    ...mode.value === 'grant' ? { stage: stage.value, granted_on: grantedOn.value } : {},
}));
const canSave = computed(() => isStaff.value && viewing.value && !loading.value && !saving.value && player.value?.user_id === userId.value && validMedalOverride(input.value, definition.value, !!currentOverride.value, !!currentGrant.value));
let playerRequest = 0;
let catalogRequest = 0;

function definitionLabel(itemCode: string) {
    const item = catalog.value.find((entry) => entry.code === itemCode);
    return item ? `${medalSeriesLabel(item.series, locale.value)} / ${item.code}${item.active ? '' : ` (${t('local.inactive')})`}` : `${itemCode} (${t('local.deleted')})`;
}

function stageLabel(itemCode: string, value: number | null) {
    if (value === null) return '—';
    const item = catalog.value.find((entry) => entry.code === itemCode);
    const label = item ? medalStageLabel(item.series, value) : '';
    return label ? `${label} (${value})` : String(value);
}

async function loadCatalog() {
    if (!isStaff.value || !viewing.value) return;
    const request = ++catalogRequest;
    catalogError.value = false;
    try {
        const data = await fetchStaffMedalCatalog();
        if (request !== catalogRequest || !isStaff.value || !viewing.value) return;
        catalog.value = data;
        catalogLoaded.value = true;
    } catch {
        if (request === catalogRequest && isStaff.value && viewing.value) catalogError.value = true;
    }
}

async function loadPlayer(preserveNotice = false) {
    if (!isStaff.value || !viewing.value || !validUser.value || userId.value === undefined) return;
    const id = userId.value;
    const request = ++playerRequest;
    loading.value = true;
    error.value = '';
    if (!preserveNotice) notice.value = '';
    try {
        const data = await fetchStaffPlayerMedals(id);
        if (request !== playerRequest || userId.value !== id || !isStaff.value || !viewing.value) return;
        player.value = data;
        if (!preserveNotice) refreshPlayerMedals(id);
    } catch {
        if (request === playerRequest && isStaff.value && viewing.value) error.value = t('local.loadFailed');
    } finally {
        if (request === playerRequest) loading.value = false;
    }
}

function prepareAuto(item: StaffMedalOverride) {
    code.value = item.definition_code;
    scope.value = item.scope_key;
    mode.value = 'auto';
    reason.value = '';
}

async function save() {
    if (!canSave.value) return;
    const submitted = { ...input.value };
    const request = playerRequest;
    saving.value = true;
    error.value = '';
    notice.value = '';
    try {
        const result = await setMedalOverride(submitted);
        if (request !== playerRequest || !isStaff.value || !viewing.value || userId.value !== submitted.user_id) return;
        notice.value = t(result.enqueued ? 'local.queued' : 'local.saved');
        reason.value = '';
        await loadPlayer(true);
    } catch {
        if (request === playerRequest && isStaff.value && viewing.value && userId.value === submitted.user_id) error.value = t('local.saveFailed');
    } finally {
        saving.value = false;
    }
}

watch(userId, () => {
    playerRequest += 1;
    player.value = null;
    loading.value = false;
    error.value = '';
    notice.value = '';
    code.value = '';
    scope.value = '';
    mode.value = 'grant';
    reason.value = '';
    grantedOn.value = '';
}, { flush: 'sync' });
watch(code, () => {
    stage.value = undefined;
    if (definition.value?.manual_only === true && mode.value === 'auto') mode.value = 'grant';
}, { flush: 'sync' });
watch(canEditScope, (enabled) => {
    if (!enabled) scope.value = '';
});

function deactivate() {
    viewing.value = false;
    playerRequest += 1;
    catalogRequest += 1;
    loading.value = false;
}
onActivated(() => {
    viewing.value = true;
});
onDeactivated(deactivate);
onUnmounted(deactivate);

const i18nMessages = {
    'zh-cn': { local: {
        staffOnly: '仅管理员可使用勋章管理。',
        reload: '重新加载',
        medal: '勋章',
        scope: '届次 / 范围键（可选）',
        scopeHelp: '发放普通勋章和年度奖时留空。年度奖已包含年份。其他按届次发放的赛事勋章在此填写届次。',
        action: '操作',
        grant: '强制发放',
        revoke: '撤销 / 禁止发放',
        auto: '恢复自动',
        manualGrantHelp: '发放这枚一次性勋章。已获得的授予日期和佩戴记录会保留。',
        manualRevokeHelp: '撤销当前授予，并从玩家的佩戴列表中移除这枚勋章。',
        grantHelp: '锁定指定档位，直到恢复自动。不会改写真实进度，也不会连带发放衍生勋章。',
        revokeHelp: '撤销当前授予，并禁止自动发放；尚未获得时也可提前禁发，直到恢复自动。',
        autoHelp: '解除该范围的人工决定，等待后台任务按真实进度重算。',
        stage: '档位',
        selectStage: '选择档位',
        grantedOn: '授予日期',
        reason: '原因（必填）',
        apply: '应用操作',
        overrides: '当前人工决定',
        grants: '授予记录',
        history: '最近 50 条人工操作',
        revokedAt: '撤销时间',
        actor: '操作员 ID',
        date: '操作时间',
        none: '无记录',
        inactive: '已停用',
        deleted: '定义已删除',
        saved: '人工决定已保存。',
        queued: '已恢复自动，等待后台任务重算。请稍后点击重新加载查看结果。',
        catalogFailed: '勋章目录加载失败。',
        loadFailed: '玩家勋章加载失败，请重新加载。',
        saveFailed: '操作未保存，请检查参数和权限后重试。',
    } },
    en: { local: {
        staffOnly: 'Medal management is available to staff only.',
        reload: 'Reload',
        medal: 'Medal',
        scope: 'Edition / scope key (optional)',
        scopeHelp: 'Leave blank when granting ordinary medals or annual awards. Annual awards already include the year. For other tournament medals awarded by edition, enter the edition here.',
        action: 'Action',
        grant: 'Force grant',
        revoke: 'Revoke / block grants',
        auto: 'Restore automatic',
        manualGrantHelp: 'Award this one-time medal. Existing award dates and pins are kept.',
        manualRevokeHelp: 'Revoke the current award and remove it from the player’s pinned medals.',
        grantHelp: 'Locks the selected stage until automatic awards are restored. Actual progress and derived medals are unchanged.',
        revokeHelp: 'Revokes the current award and blocks automatic grants, including before a medal is earned, until automatic awards are restored.',
        autoHelp: 'Removes the manual decision for this scope. A background task will recalculate from actual progress.',
        stage: 'Stage',
        selectStage: 'Select a stage',
        grantedOn: 'Award date',
        reason: 'Reason (required)',
        apply: 'Apply action',
        overrides: 'Current manual decisions',
        grants: 'Award records',
        history: 'Latest 50 manual actions',
        revokedAt: 'Revoked at',
        actor: 'Operator ID',
        date: 'Action time',
        none: 'No records',
        inactive: 'Inactive',
        deleted: 'Definition deleted',
        saved: 'Manual decision saved.',
        queued: 'Automatic awards restored; waiting for the background task. Reload shortly to see the result.',
        catalogFailed: 'The medal catalog could not be loaded.',
        loadFailed: 'Player medals could not be loaded. Please reload.',
        saveFailed: 'The action was not saved. Check the parameters and permissions, then retry.',
    } },
    es: { local: {
        staffOnly: 'El manejo de medallas está disponible solo para personal.',
        reload: 'Recargar',
        medal: 'Medalla',
        scope: 'Clave de edición/alcance (opcional)',
        scopeHelp: 'Deja este campo en blanco al otorgar medallas ordinarias o premios anuales. Los premios anuales ya incluyen el año. Para otras medallas de torneo que se otorgan por edición, indica aquí la edición.',
        action: 'Acción',
        grant: 'Conceder manualmente',
        revoke: 'Revocar o bloquear concesiones',
        auto: 'Restablecer concesión automática',
        manualGrantHelp: 'Otorga esta medalla de una sola concesión. Se conservan la fecha y la fijación existentes.',
        manualRevokeHelp: 'Revoca la concesión actual y retira la medalla de las fijaciones del jugador.',
        grantHelp: 'Bloquea la etapa seleccionada hasta que se restablezcan los premios automáticos. El progreso real y las medallas derivadas permanecen sin cambios.',
        revokeHelp: 'Revoca la concesión actual y bloquea los premios automáticos, incluso antes de que se obtenga la medalla, hasta que se restablezcan los premios automáticos.',
        autoHelp: 'Elimina la decisión manual para este alcance. Una tarea en segundo plano recalculará a partir del progreso real.',
        stage: 'Etapa',
        selectStage: 'Selecciona una etapa',
        grantedOn: 'Fecha de concesión',
        reason: 'Motivo (obligatorio)',
        apply: 'Aplicar acción',
        overrides: 'Decisiones manuales actuales',
        grants: 'Registros de concesión',
        history: 'Últimas 50 acciones manuales',
        revokedAt: 'Revocada en',
        actor: 'ID del operador',
        date: 'Hora de acción',
        none: 'Sin registros',
        inactive: 'Inactiva',
        deleted: 'Definición eliminada',
        saved: 'Decisión manual guardada.',
        queued: 'Premios automáticos restablecidos; esperando la tarea en segundo plano. Recarga pronto para ver el resultado.',
        catalogFailed: 'No se pudo cargar el catálogo de medallas.',
        loadFailed: 'No se pudieron cargar las medallas del jugador. Por favor, recarga.',
        saveFailed: 'La acción no se guardó. Revisa los parámetros y permisos, luego vuelve a intentarlo.',
    } },
};
const { t, locale } = useI18n({ messages: i18nMessages });

watch([isStaff, viewing], () => {
    if (!isStaff.value || !viewing.value) {
        playerRequest += 1;
        catalogRequest += 1;
        player.value = null;
        loading.value = false;
        error.value = '';
        notice.value = '';
        return;
    }
    if (!catalogLoaded.value) void loadCatalog();
}, { immediate: true });
</script>

<style scoped>
.player-form,
.override-form {
    display: flex;
    flex-wrap: wrap;
    align-items: end;
    gap: 8px;
    margin-bottom: 8px;
}

label {
    display: grid;
    gap: 4px;
    width: 280px;
    max-width: 100%;
}

.help {
    width: 100%;
    margin: 0;
}

input[type='date'] {
    color: var(--ui-text-color-primary);
    background: var(--ui-bg-color);
    border: 1px solid var(--ui-border-color);
}
</style>
