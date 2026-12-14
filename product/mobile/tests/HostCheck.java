// Run from product/mobile with "java tests/HostCheck.java" on a JDK 17+.
import com.sun.source.util.JavacTask;
import java.nio.file.*;
import java.util.*;
import javax.tools.*;

class HostCheck {
    public static void main(String[] args) throws Exception {
        Path root = Path.of("android/src/main/java/app/hyperagent/client");
        JavaCompiler compiler = ToolProvider.getSystemJavaCompiler();
        if (compiler == null) throw new IllegalStateException("Use a full JDK");
        var diagnostics = new DiagnosticCollector<JavaFileObject>();
        try (var source = compiler.getStandardFileManager(diagnostics, null, null)) {
            var task = (JavacTask) compiler.getTask(null, source, diagnostics, List.of("-source", "17", "-Xlint:-options"),
                    null, source.getJavaFileObjects(root.resolve("MainActivity.java"), root.resolve("Workspace.java")));
            task.parse();
            if (!diagnostics.getDiagnostics().isEmpty()) throw new AssertionError(diagnostics.getDiagnostics());
        }
        // Test the actual platform-independent host policy with a temporary launcher.
        Path check = Files.createTempDirectory("hyper-agent-check-");
        try {
            String workspace = Files.readString(root.resolve("Workspace.java"))
                    .replace("package app.hyperagent.client;", "");
            Path tests = check.resolve("Check.java");
            Files.writeString(tests, workspace.replace("final class Workspace {", """
                final class Workspace {
                    public static void main(String[] args) {
                        if (!"https://jobs.example.com".equals(configure(" https://JOBS.example.com:443/ "))) throw new AssertionError();
                        if (!"https://jobs.example.com:8443".equals(configure("https://jobs.example.com:8443"))) throw new AssertionError();
                        if (!"https://jobs.example.com".equals(httpsOrigin("https://jobs.example.com/api/export.xlsx?days=7"))) throw new AssertionError();
                        if ("https://jobs.example.com".equals(httpsOrigin("https://jobs.example.com.evil.example"))) throw new AssertionError();
                        for (String s : new String[]{null, "", "http://jobs.example.com", "file:///etc/hosts", "https://user:pw@example.com",
                            "https://jobs.example.com/a", "https://jobs.example.com/?token=a", "https://jobs.example.com/#abc",
                            "https://jobs.example.com:65536", "https://jobs.example.com:0", "https://jobs.example.com:",
                            "https://example.com@jobs.example.com"}) {
                            if (configure(s) != null) throw new AssertionError("Should reject " + s);
                        }
                    }
                """));
            if (new ProcessBuilder("java", tests.toString()).inheritIO().start().waitFor() != 0) {
                throw new AssertionError("Origin tests failed");
            }
            System.out.println("Android Java source parsed and 16 workspace policy checks passed.");
        } finally {
            Files.deleteIfExists(check.resolve("Check.java"));
            Files.deleteIfExists(check);
        }
    }
}
