package com.defactory.worker;

import com.tngtech.archunit.core.importer.ImportOption;
import com.tngtech.archunit.junit.AnalyzeClasses;
import com.tngtech.archunit.junit.ArchTest;
import com.tngtech.archunit.lang.ArchRule;

import static com.tngtech.archunit.lang.syntax.ArchRuleDefinition.noClasses;

/**
 * Dune-for-Data mechanical boundary enforcement.
 * Violations fail the build instead of relying on prose reminders in AGENTS.md.
 */
@AnalyzeClasses(
        packages = "com.defactory.worker",
        importOptions = ImportOption.DoNotIncludeTests.class
)
public class ArchitectureTest {

    @ArchTest
    static final ArchRule domain_must_not_depend_on_frameworks_or_adapters =
            noClasses()
                    .that().resideInAPackage("..domain..")
                    .should().dependOnClassesThat()
                    .resideInAnyPackage(
                            "..application..",
                            "..consumer..",
                            "..ledger..",
                            "..analytics..",
                            "..config..",
                            "org.springframework..",
                            "org.apache.kafka..",
                            "java.sql..",
                            "java.net.http.."
                    );

    @ArchTest
    static final ArchRule application_must_not_depend_on_adapters =
            noClasses()
                    .that().resideInAPackage("..application..")
                    .should().dependOnClassesThat()
                    .resideInAnyPackage(
                            "..consumer..",
                            "..ledger..",
                            "..analytics..",
                            "org.apache.kafka..",
                            "java.sql..",
                            "java.net.http.."
                    );

    @ArchTest
    static final ArchRule consumer_must_not_access_ledger_or_analytics_directly =
            noClasses()
                    .that().resideInAPackage("..consumer..")
                    .should().dependOnClassesThat()
                    .resideInAnyPackage("..ledger..", "..analytics..");

    @ArchTest
    static final ArchRule analytics_must_not_write_to_ledger_or_depend_on_consumer =
            noClasses()
                    .that().resideInAPackage("..analytics..")
                    .should().dependOnClassesThat()
                    .resideInAnyPackage("..ledger..", "..consumer..");

    @ArchTest
    static final ArchRule ledger_must_not_depend_on_analytics_or_consumer =
            noClasses()
                    .that().resideInAPackage("..ledger..")
                    .should().dependOnClassesThat()
                    .resideInAnyPackage("..analytics..", "..consumer..");
}
