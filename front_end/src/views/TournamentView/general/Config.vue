<template>
    <form ref="configForm" class="general-config" @submit.prevent="save">
        <fieldset class="language-settings">
            <details class="general-edit-rules" data-cy="general-text-rules">
                <summary>{{ t('local.textRules') }}</summary>
                <p>{{ t('local.textTiming') }}</p>
                <p>{{ t('local.textValues', { nameLimit: tournamentTextLimits.name, descriptionLimit: tournamentTextLimits.description }) }}</p>
            </details>
            <label>{{ t('local.defaultLanguage') }}<select v-model="defaultLanguage" :disabled="disabled || saving || applicationFrozen" class="base-select" data-cy="default-language"><option v-for="language in languages" :key="language" :value="language">{{ tournamentLanguageLabel(language) }} ({{ language }})</option></select></label>
            <div class="language-list" data-cy="enabled-languages">
                <span v-for="language in languages" :key="language" class="language-chip" :data-language="language">
                    {{ tournamentLanguageLabel(language) }} <code>{{ language }}</code>
                    <span v-if="language === defaultLanguage" class="text-small">{{ t('local.default') }}</span>
                    <BaseButton v-else text type="danger" size="small" class="square-button" :title="t('local.removeLanguage')" :aria-label="`${t('local.removeLanguage')} ${language}`" :disabled="disabled || saving || applicationFrozen" @click="removeLanguage(language)">
                        <i class="pi pi-times" />
                    </BaseButton>
                </span>
                <BaseButton :disabled="disabled || saving || applicationFrozen" data-cy="add-language" @click="toggleLanguageSearch">
                    <i class="pi pi-plus" />{{ t('local.addLanguage') }}
                </BaseButton>
            </div>
            <ElSelect v-if="addingLanguage" ref="languageSelect" v-model="languageCandidate" filterable allow-create default-first-option :disabled="disabled || saving || applicationFrozen" :placeholder="t('local.languageCode')" :aria-label="t('local.languageCode')" class="language-select" data-cy="language-candidate" @change="addLanguage">
                <ElOption v-for="language in tournamentTextLanguages" :key="language.lang" :value="language.lang" :label="`${language.text} (${language.lang})`" :disabled="languages.some((code) => code.toLowerCase() === language.lang)" />
            </ElSelect>
            <p v-if="addingLanguage && languageError" class="text-danger" role="alert">
                {{ t(`local.${languageError}`) }}
            </p>
            <fieldset v-for="field in textFields" :key="field" :disabled="disabled || saving || applicationFrozen">
                <legend>{{ t(field === 'name' ? 'prop.name' : 'prop.description') }}</legend>
                <div v-for="language in orderedLanguages" :key="language" class="translation-row">
                    <label :for="`${id}-${field}-${language}`">
                        <span>{{ tournamentLanguageLabel(language) }} <span v-if="language === defaultLanguage" class="text-small">{{ t('local.default') }}</span></span>
                        <code>{{ language }}</code>
                    </label>
                    <div class="translation-value">
                        <input v-if="field === 'name'" :id="`${id}-${field}-${language}`" :value="names[language] ?? ''" class="base-input" :aria-label="`${t('prop.name')} ${language}`" :aria-required="language === defaultLanguage" :aria-invalid="!!textErrors[`${field}:${language}`]" :aria-describedby="textErrors[`${field}:${language}`] ? `${id}-${field}-${language}-error` : undefined" data-cy="localized-text" :data-field="field" :data-language="language" @input="updateText(field, language, $event)">
                        <textarea v-else :id="`${id}-${field}-${language}`" :value="descriptions[language] ?? ''" class="base-input" rows="4" :aria-label="`${t('prop.description')} ${language}`" :aria-required="language === defaultLanguage" :aria-invalid="!!textErrors[`${field}:${language}`]" :aria-describedby="textErrors[`${field}:${language}`] ? `${id}-${field}-${language}-error` : undefined" data-cy="localized-text" :data-field="field" :data-language="language" @input="updateText(field, language, $event)" />
                        <p v-if="textErrors[`${field}:${language}`]" :id="`${id}-${field}-${language}-error`" class="text-danger" role="alert">
                            {{ t(`local.${textErrors[`${field}:${language}`]}`, { limit: tournamentTextLimits[field] }) }}
                        </p>
                    </div>
                </div>
            </fieldset>
            <section class="text-preview">
                <label>{{ t('local.preview') }}<select v-model="previewLanguage" :disabled="disabled || saving" class="base-select" data-cy="preview-language"><option v-for="language in languages" :key="language" :value="language">{{ tournamentLanguageLabel(language) }} ({{ language }})</option></select></label>
                <div data-cy="text-preview">
                    <strong>{{ resolveTournamentTranslation(names, previewLanguage, defaultLanguage) || '--' }}</strong>
                    <div class="preview-description">
                        {{ resolveTournamentTranslation(descriptions, previewLanguage, defaultLanguage) || '--' }}
                    </div>
                </div>
            </section>
        </fieldset>
        <fieldset>
            <details class="general-edit-rules" data-cy="general-schedule-rules">
                <summary>{{ t('local.scheduleRules') }}</summary>
                <p>{{ t('local.scheduleTiming') }}</p>
                <p>{{ t('local.scheduleValues') }}</p>
            </details>
            <label data-cy="start-time">{{ t('prop.start_time') }}<ElDatePicker v-model="start" type="datetime" :disabled="disabled || saving || applicationFrozen" /></label>
            <label data-cy="end-time">{{ t('prop.end_time') }}<ElDatePicker v-model="end" type="datetime" :disabled="disabled || saving || applicationFrozen" /></label>
            <label>{{ t('local.registrationMode') }}<select v-model="mode" :disabled="disabled || saving || applicationFrozen" class="base-select"><option value="fixed">{{ t('local.fixed') }}</option><option value="window">{{ t('local.window') }}</option></select></label>
            <label v-if="mode === 'window'">{{ t('local.duration') }}<input v-model.number="minutes" :disabled="disabled || saving || applicationFrozen" class="base-input" type="number" min="1" step="1" required></label>
        </fieldset>
        <details class="general-edit-rules" data-cy="general-access-rules">
            <summary>{{ t('local.accessRules') }}</summary>
            <p>{{ t('local.accessTiming') }}</p>
            <p>{{ t('local.accessEffect') }}</p>
        </details>
        <label class="checkbox"><input v-model="liveUpdate" class="checkbox-input" type="checkbox" data-cy="live-update" :disabled="disabled || saving || applicationFrozen"><span>{{ t('local.liveUpdate') }}</span></label>
        <details class="general-edit-rules" data-cy="general-arbiter-rules">
            <summary>{{ t('local.arbiterRules') }}</summary>
            <p>{{ t('local.arbiterTiming') }}</p>
            <p>{{ t('local.arbiterEffect') }}</p>
        </details>
        <label class="checkbox"><input v-model="allowArbiter" class="checkbox-input" type="checkbox" data-cy="allow-arbiter" :disabled="disabled || saving || applicationFrozen"><span>{{ t('local.allowArbiter') }}</span></label>
        <p v-if="error" class="text-danger" role="alert">
            {{ t('local.invalid') }}
        </p>
        <BaseButton native-type="submit" :disabled="disabled || applicationFrozen" :loading="saving">
            {{ t('button.save') }}
        </BaseButton>
    </form>
</template>

<script setup lang="ts">
import './edit-rules.css';
import { ElDatePicker, ElMessageBox, ElOption, ElSelect } from 'element-plus';
import { computed, nextTick, ref, useId, useTemplateRef, watch } from 'vue';
import type { PropType } from 'vue';
import { useI18n } from 'vue-i18n';

import BaseButton from '@/components/common/BaseButton.vue';
import { httpErrorNotification } from '@/components/Notifications';
import type { GeneralConfig } from '@/utils/generalTournament';
import { normalizeTournamentLanguage, resolveTournamentTranslation, serializeTournamentTranslations, tournamentLanguageLabel, tournamentTextLanguages, tournamentTextLimits, validateTournamentText } from '@/utils/tournamentText';
import type { TournamentTextErrors, TournamentTextField } from '@/utils/tournamentText';

const props = defineProps({
    value: { type: Object as PropType<GeneralConfig>, default: undefined },
    saveConfig: { type: Function as PropType<(config: GeneralConfig) => Promise<void>>, required: true },
    applicationFrozen: { type: Boolean, default: false },
    disabled: { type: Boolean, default: false },
});
const names = ref<Record<string, string>>({});
const descriptions = ref<Record<string, string>>({});
const id = useId();
const configForm = useTemplateRef<HTMLFormElement>('configForm');
const languageSelect = useTemplateRef<InstanceType<typeof ElSelect>>('languageSelect');
const textFields = ['name', 'description'] as const;
const languages = ref<string[]>([]);
const defaultLanguage = ref('en');
const orderedLanguages = computed(() => [defaultLanguage.value, ...languages.value.filter((language) => language !== defaultLanguage.value)]);
const previewLanguage = ref('en');
const addingLanguage = ref(false);
const languageCandidate = ref<string>();
const languageError = ref<'invalidLanguage' | 'duplicateLanguage'>();
const textErrors = ref<TournamentTextErrors>({});
const start = ref<Date | null>(null);
const end = ref<Date | null>(null);
const mode = ref<'fixed' | 'window'>('fixed');
const minutes = ref(120);
const liveUpdate = ref(false);
const allowArbiter = ref(false);
const error = ref(false);
const saving = ref(false);
function loadConfig(value: GeneralConfig | undefined) {
    names.value = { ...value?.name };
    descriptions.value = { ...value?.description };
    languages.value = [...new Set([...Object.keys(names.value), ...Object.keys(descriptions.value)])];
    const currentLocale = locale.value.toLowerCase();
    const preferred = currentLocale === 'dev' ? 'en' : currentLocale;
    defaultLanguage.value = languages.value.find((language) => language.toLowerCase() === preferred.toLowerCase()) ?? languages.value.find((language) => language.split('-')[0] === preferred.split('-')[0]) ?? languages.value[0] ?? preferred;
    if (!languages.value.length) languages.value = [defaultLanguage.value];
    previewLanguage.value = defaultLanguage.value;
    addingLanguage.value = false;
    languageCandidate.value = undefined;
    languageError.value = undefined;
    textErrors.value = {};
    if (!value) return;
    start.value = new Date(value.start_time);
    end.value = new Date(value.end_time);
    mode.value = value.registration_mode;
    minutes.value = (value.participant_duration ?? 7200) / 60;
    liveUpdate.value = value.live_update;
    allowArbiter.value = value.allow_arbiter;
}
watch(defaultLanguage, () => {
    textErrors.value = {};
});
function updateText(field: TournamentTextField, language: string, event: Event) {
    if (props.applicationFrozen) return;
    (field === 'name' ? names.value : descriptions.value)[language] = (event.target as HTMLInputElement | HTMLTextAreaElement).value;
    Reflect.deleteProperty(textErrors.value, `${field}:${language}`);
}
async function toggleLanguageSearch() {
    if (props.disabled || saving.value || props.applicationFrozen) return;
    addingLanguage.value = !addingLanguage.value;
    languageError.value = undefined;
    if (addingLanguage.value) {
        await nextTick();
        languageSelect.value?.focus();
    }
}
async function addLanguage(value: unknown) {
    if (props.disabled || saving.value || props.applicationFrozen || typeof value !== 'string') return;
    let language: string;
    try {
        language = normalizeTournamentLanguage(value);
    } catch {
        languageError.value = 'invalidLanguage';
        return;
    }
    if (languages.value.some((code) => code.toLowerCase() === language)) {
        languageError.value = 'duplicateLanguage';
        return;
    }
    languages.value.push(language);
    languageCandidate.value = undefined;
    languageError.value = undefined;
    await nextTick();
    configForm.value?.querySelector<HTMLInputElement>(`[data-field="name"][data-language="${CSS.escape(language)}"]`)?.focus();
}
async function removeLanguage(language: string) {
    if (props.disabled || saving.value || props.applicationFrozen || language === defaultLanguage.value) return;
    if (names.value[language]?.trim() || descriptions.value[language]?.trim()) {
        const confirmed = await ElMessageBox.confirm(t('local.removeConfirm', { language: tournamentLanguageLabel(language) }), t('local.removeLanguage'), {
            confirmButtonText: t('button.confirm'), cancelButtonText: t('button.cancel'), type: 'warning',
        }).then(() => true, () => false);
        if (!confirmed || props.disabled || saving.value || props.applicationFrozen || language === defaultLanguage.value) return;
    }
    languages.value = languages.value.filter((code) => code !== language);
    Reflect.deleteProperty(names.value, language);
    Reflect.deleteProperty(descriptions.value, language);
    Reflect.deleteProperty(textErrors.value, `name:${language}`);
    Reflect.deleteProperty(textErrors.value, `description:${language}`);
    if (previewLanguage.value === language) previewLanguage.value = defaultLanguage.value;
}
async function save() {
    if (props.applicationFrozen || props.disabled || saving.value) return;
    error.value = false;
    textErrors.value = validateTournamentText(names.value, descriptions.value, defaultLanguage.value);
    if (Object.keys(textErrors.value).length) {
        await nextTick();
        configForm.value?.querySelector<HTMLElement>('[aria-invalid="true"]')?.focus();
        return;
    }
    let value: GeneralConfig;
    try {
        if (!start.value || !end.value || start.value >= end.value) throw new Error('general.invalid_time');
        if (mode.value === 'window' && (!Number.isInteger(minutes.value * 60) || minutes.value <= 0)) throw new Error('general.invalid_duration');
        value = { name: serializeTournamentTranslations(names.value), description: serializeTournamentTranslations(descriptions.value), row_type: props.value?.row_type ?? [], start_time: start.value.toISOString(), end_time: end.value.toISOString(), registration_mode: mode.value, participant_duration: mode.value === 'window' ? minutes.value * 60 : null, live_update: liveUpdate.value, allow_arbiter: allowArbiter.value };
    } catch {
        error.value = true;
        return;
    }
    saving.value = true;
    try {
        await props.saveConfig(value);
    } catch (failure) {
        httpErrorNotification(failure);
    } finally {
        saving.value = false;
    }
}
const i18nMessages = {
    'zh-cn': { local: {
        textRules: '名称与描述的修改规则',
        textTiming: '仅在申请待审核时可修改名称、描述及其翻译；审核通过后冻结，不再允许增删语言或修改内容。',
        textValues: '默认语言的名称和描述必填；名称每种语言最多 {nameLimit} 字，描述最多 {descriptionLimit} 字。默认语言只用于本次编辑和预览，不保存为比赛的展示默认语言。',
        scheduleRules: '赛程与报名形式的修改规则',
        scheduleTiming: '整场起止时间、报名形式和个人时长仅在待审核时可修改；审核通过后冻结，即使尚无人报名也不能修改。',
        scheduleValues: '开始时间必须早于结束时间。个人时长仅适用于自选参赛时间，按正整数分钟设置。',
        accessRules: '主办方取数的修改规则',
        accessTiming: '主办方提前取数开关仅在待审核时可修改；审核通过后冻结。',
        accessEffect: '开启后，主办方在审核通过后即可读取成绩和整场录像数据；关闭时须等整场比赛结束。该开关不公开录像或即时成绩，颁奖后的结果与导出权限不受它影响。',
        defaultLanguage: '默认语言',
        default: '默认',
        addLanguage: '添加语言',
        removeLanguage: '移除语言',
        languageCode: '语言或代码',
        invalidLanguage: '语言代码无效，请使用连字符，例如 en-au。',
        duplicateLanguage: '该语言已经添加。',
        removeConfirm: '移除「{language}」的名称和描述？',
        preview: '预览语言',
        required: '请填写默认语言的内容。',
        tooLong: '最多 {limit} 字。',
        registrationMode: '报名形式',
        fixed: '固定比赛时间',
        window: '自选参赛时间',
        duration: '个人时长（分钟）',
        liveUpdate: '主办方可在比赛结束前读取数据',
        arbiterRules: 'Arbiter 与 AVF 的修改规则',
        arbiterTiming: '仅在待审核时可修改；审核通过后冻结。',
        arbiterEffect: '关闭后不能注册 Arbiter 标识，AVF 录像不会归入本场比赛。',
        allowArbiter: '允许 Arbiter 标识与 AVF 录像',
        invalid: '请检查名称、规则和赛程。',
    } },
    en: { local: {
        textRules: 'Name and description editing rules',
        textTiming: 'Names, descriptions and translations are editable only while the application awaits approval. Approval freezes the text and prevents adding or removing languages.',
        textValues: 'Both default-language fields are required. Each language allows {nameLimit} characters for the name and {descriptionLimit} for the description. The default language applies only to editing and preview, not the saved display language.',
        scheduleRules: 'Schedule and registration editing rules',
        scheduleTiming: 'The schedule, registration mode and personal duration are editable only while awaiting approval. Approval freezes them, even if nobody has registered yet.',
        scheduleValues: 'Start must precede end. Personal duration applies only to personal windows and uses positive whole minutes.',
        accessRules: 'Host data access rules',
        accessTiming: 'Early host data access is editable only while awaiting approval. Approval freezes this setting.',
        accessEffect: 'Enabled: the host can read results and tournament replay data after approval. Disabled: access starts when the whole tournament ends. This does not publish replays or live results, and does not change access after awards.',
        defaultLanguage: 'Default language',
        default: 'Default',
        addLanguage: 'Add language',
        removeLanguage: 'Remove language',
        languageCode: 'Language or code',
        invalidLanguage: 'Invalid language code. Use hyphens, for example en-au.',
        duplicateLanguage: 'This language is already enabled.',
        removeConfirm: 'Remove the name and description in {language}?',
        preview: 'Preview language',
        required: 'Enter the default-language text.',
        tooLong: 'Maximum {limit} characters.',
        registrationMode: 'Registration',
        fixed: 'Fixed schedule',
        window: 'Choose a personal window',
        duration: 'Personal duration (minutes)',
        liveUpdate: 'Allow host access to data before the tournament ends',
        arbiterRules: 'Arbiter and AVF editing rules',
        arbiterTiming: 'Editable only while awaiting approval. Approval freezes this setting.',
        arbiterEffect: 'When disabled, Arbiter identifiers cannot be registered and AVF replays do not enter this tournament.',
        allowArbiter: 'Allow Arbiter identifiers and AVF replays',
        invalid: 'Check the names, rules and schedule.',
    } },
    es: { local: {
        textRules: 'Reglas para modificar nombre y descripción',
        textTiming: 'Los nombres, descripciones y traducciones solo se pueden modificar mientras la solicitud espera aprobación. Tras aprobarla, se congelan y no se pueden añadir ni quitar idiomas.',
        textValues: 'Ambos campos del idioma predeterminado son obligatorios. Cada idioma admite {nameLimit} caracteres para el nombre y {descriptionLimit} para la descripción. El idioma predeterminado solo se usa al editar y previsualizar, no se guarda como idioma de visualización.',
        scheduleRules: 'Reglas para modificar horario e inscripción',
        scheduleTiming: 'El horario, la forma de inscripción y la duración personal solo se pueden modificar mientras se espera la aprobación. Tras aprobarse quedan congelados, aunque nadie se haya inscrito.',
        scheduleValues: 'El inicio debe ser anterior al final. La duración personal solo se aplica a los horarios personales y se expresa en minutos enteros positivos.',
        accessRules: 'Reglas de acceso del organizador a los datos',
        accessTiming: 'El acceso anticipado del organizador a los datos solo se puede modificar mientras se espera la aprobación. Después queda congelado.',
        accessEffect: 'Activado: el organizador puede leer resultados y datos de repeticiones desde la aprobación. Desactivado: debe esperar al final del torneo. No publica repeticiones ni resultados en directo, ni cambia el acceso tras premiar.',
        defaultLanguage: 'Idioma predeterminado',
        default: 'Predeterminado',
        addLanguage: 'Añadir idioma',
        removeLanguage: 'Quitar idioma',
        languageCode: 'Idioma o código',
        invalidLanguage: 'Código de idioma no válido. Usa guiones, por ejemplo en-au.',
        duplicateLanguage: 'Este idioma ya está activado.',
        removeConfirm: '¿Quitar el nombre y la descripción en {language}?',
        preview: 'Idioma de la vista previa',
        required: 'Introduce el texto del idioma predeterminado.',
        tooLong: 'Máximo de {limit} caracteres.',
        registrationMode: 'Inscripción',
        fixed: 'Horario fijo',
        window: 'Elegir horario personal',
        duration: 'Duración personal (minutos)',
        liveUpdate: 'Permitir al organizador leer datos antes del cierre',
        arbiterRules: 'Reglas para modificar Arbiter y AVF',
        arbiterTiming: 'Solo se puede modificar mientras se espera la aprobación. Después queda congelado.',
        arbiterEffect: 'Al desactivarlo, no se pueden registrar identificadores Arbiter ni incluir repeticiones AVF en este torneo.',
        allowArbiter: 'Permitir identificadores Arbiter y repeticiones AVF',
        invalid: 'Revisa nombres, reglas y horario.',
    } },
};
const { t, locale } = useI18n({ messages: i18nMessages });
watch(() => props.value, loadConfig, { immediate: true });
</script>

<style scoped>
.general-config {
    display: grid;
    gap: 0.75rem;
    container-type: inline-size;
}
fieldset {
    display: grid;
    gap: 0.5rem;
    border: 1px solid var(--ui-border-color);
    padding: 0.5rem;
    min-width: 0;
}
label:not(.checkbox) {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 0.5rem;
}
.language-list {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 0.5rem;
}
.language-chip {
    display: inline-flex;
    flex-wrap: wrap;
    align-items: center;
    max-width: 100%;
    gap: 0.375rem;
    border: 1px solid var(--ui-border-color);
    padding: 0.25rem 0.5rem;
}
.language-chip code, .translation-row code {
    color: var(--ui-text-color-secondary);
    overflow-wrap: anywhere;
    min-width: 0;
}
.language-select {
    width: min(100%, 24rem);
}
.translation-row {
    display: grid;
    grid-template-columns: minmax(7rem, 11rem) minmax(0, 1fr);
    align-items: start;
    gap: 0.5rem;
}
.translation-row > label {
    display: grid;
    align-content: start;
    gap: 0.25rem;
}
.translation-value {
    min-width: 0;
}
.translation-value input, .translation-value textarea {
    width: 100%;
    box-sizing: border-box;
}
.translation-value textarea {
    resize: vertical;
}
.translation-value [aria-invalid='true'] {
    border-color: var(--ui-color-danger);
}
.translation-value p {
    margin: 0.25rem 0 0;
}
.text-preview {
    display: grid;
    gap: 0.5rem;
    overflow-wrap: anywhere;
}
.preview-description {
    white-space: pre-wrap;
    overflow-wrap: anywhere;
    margin-top: 0.5rem;
}
@container (max-width: 420px) {
    .translation-row {
        grid-template-columns: minmax(0, 1fr);
    }
}
</style>
