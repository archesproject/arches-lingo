<script setup lang="ts">
import HelpInterpolatedText from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpInterpolatedText.vue";
import HelpList from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpList.vue";
import HelpListItem from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpListItem.vue";
import HelpSection from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpSection.vue";
</script>

<template>
    <HelpSection
        icon="pi-question-circle"
        :title="$gettext('Support & Resources')"
    >
        <HelpList>
            <HelpListItem icon="pi-github">
                <HelpInterpolatedText
                    :message="
                        $gettext(
                            'Report issues or contribute on %{githubLink}.',
                        )
                    "
                >
                    <template #githubLink>
                        <a
                            class="help-link"
                            href="https://github.com/archesproject/arches-lingo"
                            target="_blank"
                            rel="noopener noreferrer"
                            >GitHub</a
                        >
                    </template>
                </HelpInterpolatedText>
            </HelpListItem>
            <HelpListItem icon="pi-book">
                <HelpInterpolatedText
                    :message="
                        $gettext(
                            'Visit %{archesProjectLink} for platform documentation.',
                        )
                    "
                >
                    <template #archesProjectLink>
                        <a
                            class="help-link"
                            href="https://www.archesproject.org"
                            target="_blank"
                            rel="noopener noreferrer"
                            >archesproject.org</a
                        >
                    </template>
                </HelpInterpolatedText>
            </HelpListItem>
        </HelpList>
    </HelpSection>
</template>

<style scoped>
.help-link {
    color: var(--p-lingo-accent-color);
    text-decoration: none;
}

.help-link:hover {
    text-decoration: underline;
}
</style>
