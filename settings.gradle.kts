pluginManagement {
    repositories {
        google()
        mavenCentral()
        gradlePluginPortal()
    }
}
dependencyResolutionManagement {
    repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS)
    repositories {
        google()
        mavenCentral()
    }
}
rootProject.name = "nothing-faces"
include(":faces:orbit", ":faces:lunar", ":faces:matrix", ":faces:dial", ":faces:glow", ":faces:movement")
