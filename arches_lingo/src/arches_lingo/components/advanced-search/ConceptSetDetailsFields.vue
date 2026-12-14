<script setup lang="ts">
import { useId } from "vue";
import { useGettext } from "vue3-gettext";

import InputText from "openvue/inputtext";
import Textarea from "openvue/textarea";

defineProps<{ autofocus?: boolean }>();

const { $gettext } = useGettext();

const name = defineModel<string>("name", { required: true });
const description = defineModel<string>("description", { required: true });

const nameInputId = useId();
const descriptionInputId = useId();
</script>

<template>
    <div class="concept-set-details-fields">
        <label :for="nameInputId">{{ $gettext("Name") }}</label>
        <InputText
            :id="nameInputId"
            v-model="name"
            :placeholder="$gettext('Set name')"
            :autofocus="autofocus"
            class="full-width"
        />
        <label :for="descriptionInputId">{{ $gettext("Description") }}</label>
        <Textarea
            :id="descriptionInputId"
            v-model="description"
            :placeholder="$gettext('Optional description')"
            :rows="3"
            class="full-width"
        />
    </div>
</template>

<style scoped>
.concept-set-details-fields {
    display: flex;
    flex-direction: column;
    gap: 0.5rem;
}

.full-width {
    width: 100%;
}
</style>
