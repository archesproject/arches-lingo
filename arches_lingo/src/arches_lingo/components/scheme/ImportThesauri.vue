<script setup lang="ts">
import { computed, ref } from "vue";
import { useGettext } from "vue3-gettext";

import { useToast } from "openvue/usetoast";
import Button from "openvue/button";
import Dialog from "openvue/dialog";
import InputFile from "openvue/fileupload";
import RadioButton from "openvue/radiobutton";
import ProgressSpinner from "openvue/progressspinner";

import { importThesaurus } from "@/arches_lingo/api.ts";
import {
    DEFAULT_TOAST_LIFE,
    DEFAULT_ERROR_TOAST_LIFE,
    ERROR,
} from "@/arches_lingo/constants.ts";

const { $gettext } = useGettext();
const toast = useToast();

const emit = defineEmits<{
    (e: "imported"): void;
}>();

const visible = ref(true);
const loading = ref(false);
const file = ref<File | null>(null);
const overwriteOption = ref("overwrite");

const overwriteOptions = ref([
    {
        label: $gettext("Ignore"),
        value: "ignore",
        description: $gettext(
            "Skip Schemes and Concepts that already exist and add only new ones",
        ),
    },
    {
        label: $gettext("Overwrite"),
        value: "overwrite",
        description: $gettext(
            "Replace the labels, notes, matches and relationships of Schemes and Concepts that already exist",
        ),
    },
]);

function updateFileValue(event: { files: File[] }) {
    if (event.files && event.files.length > 0) {
        file.value = event.files[0];
    } else {
        file.value = null;
    }
}

const isValid = computed(() => {
    return Boolean(file.value && overwriteOption.value);
});

async function submit() {
    if (!isValid.value || !file.value) {
        return;
    }
    loading.value = true;
    await importThesaurus(file.value, overwriteOption.value)
        .then(() => {
            toast.add({
                severity: "success",
                life: DEFAULT_TOAST_LIFE,
                summary: $gettext("Import initiated"),
                detail: $gettext(
                    "Your import is being processed. You will be notified when it is complete.",
                ),
            });
            emit("imported");
        })
        .catch((error: Error) => {
            toast.add({
                severity: ERROR,
                life: DEFAULT_ERROR_TOAST_LIFE,
                summary: $gettext("Unable to import SKOS file"),
                detail: error.message,
            });
            loading.value = false;
        });
}
</script>

<template>
    <Dialog
        v-model:visible="visible"
        position="center"
        :draggable="false"
        :header="$gettext('Import Lingo Resources from SKOS File')"
        :close-on-escape="true"
        :modal="true"
        :pt="{
            root: {
                style: {
                    minWidth: 'min(40rem, 100%)',
                    borderRadius: '0.25rem',
                    fontFamily: 'var(--p-lingo-font-family)',
                    border: '0.125rem solid var(--p-dialog-color)',
                },
            },
            header: {
                style: {
                    background: 'var(--p-navigation-header-color)',
                    color: 'var(--p-dialog-header-text-color)',
                    borderRadius: '0',
                },
            },
            title: {
                style: {
                    fontSize: 'var(--p-lingo-font-size-large)',
                    fontWeight: 'var(--p-lingo-font-weight-normal)',
                    lineHeight: '1.2',
                },
            },
        }"
    >
        <template #default>
            <ProgressSpinner
                v-if="loading"
                style="display: flex"
                :aria-label="$gettext('Importing')"
            />
            <div v-else>
                <div class="form-field">
                    <label for="skos-file-upload">{{
                        $gettext("SKOS File")
                    }}</label>
                    <p
                        id="skos-file-upload-help"
                        class="help-text"
                    >
                        {{
                            $gettext(
                                "Supported formats: RDF/XML (.xml, .rdf), Turtle (.ttl), N-Triples (.nt)",
                            )
                        }}
                    </p>
                    <InputFile
                        v-model="file"
                        accept=".xml,.rdf,.ttl,.nt"
                        mode="basic"
                        :auto="false"
                        :choose-label="$gettext('Choose File')"
                        :multiple="false"
                        :pt="{
                            input: {
                                id: 'skos-file-upload',
                                'aria-describedby': 'skos-file-upload-help',
                            },
                        }"
                        @select="updateFileValue"
                    />
                </div>
                <div class="form-field">
                    <label id="overwrite-options-label">{{
                        $gettext("Overwrite Options")
                    }}</label>
                    <p
                        id="overwrite-options-help"
                        class="help-text"
                    >
                        {{
                            $gettext(
                                "Existing Schemes and Concepts are matched by their URI (rdf:about) in the file.",
                            )
                        }}
                    </p>
                    <div
                        class="radiogroup"
                        role="radiogroup"
                        aria-labelledby="overwrite-options-label"
                        aria-describedby="overwrite-options-help"
                    >
                        <div
                            v-for="option in overwriteOptions"
                            :key="option.value"
                            class="radio-option"
                        >
                            <div class="radio-button-and-label">
                                <RadioButton
                                    v-model="overwriteOption"
                                    name="overwrite-option"
                                    :input-id="option.value"
                                    :value="option.value"
                                    :initial-value="option.value"
                                    :invalid="!overwriteOption"
                                    :pt="{
                                        input: {
                                            'aria-describedby': `${option.value}-description`,
                                        },
                                    }"
                                />
                                <label
                                    :for="option.value"
                                    class="radio-label"
                                    >{{ option.label }}</label
                                >
                            </div>
                            <p
                                :id="`${option.value}-description`"
                                class="help-text radio-description"
                            >
                                {{ option.description }}
                            </p>
                        </div>
                    </div>
                </div>
            </div>
        </template>
        <template #footer>
            <Button
                icon="pi pi-trash"
                :label="$gettext('Cancel')"
                type="button"
                class="footer-button"
                @click="visible = false"
            />
            <Button
                icon="pi pi-file-import"
                :label="$gettext('Upload File')"
                type="submit"
                class="footer-button"
                :disabled="isValid === false || loading"
                @click="submit"
            />
        </template>
    </Dialog>
</template>
<style scoped>
.p-radiobutton {
    vertical-align: unset;
}
.p-fileupload-basic {
    justify-content: flex-start;
    padding-top: 0.25rem;
}
.form-field {
    margin-top: 1rem;
    padding-inline-start: 0.5rem;

    label {
        margin-bottom: 0.125rem;
    }

    .help-text {
        font-size: 0.875rem;
        color: var(--p-text-muted-color);
        margin: 0.25rem 0;
    }
}

.radiogroup {
    padding-top: 0.25rem;
}

.radio-option {
    margin-bottom: 0.5rem;
}
.radio-button-and-label {
    display: flex;
    align-items: center;
}
.radio-label {
    margin-inline-start: 0.5rem;
}
.form-field .radio-description {
    margin-block-start: 0;
    padding-inline-start: 1.75rem;
}

:deep(.p-dialog-title) {
    font-size: var(--p-lingo-font-size-large) !important;
    font-weight: var(--p-lingo-font-weight-normal) !important;
}

:deep(.p-fileupload-choose-button),
.footer-button {
    font-size: var(--p-lingo-font-size-small);
    border-radius: 0.125rem;
}
</style>
