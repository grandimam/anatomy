/*
 * Persistent worker for the gogsbread/ResumeParser benchmark baseline.
 * Compiled by setup.sh against the upstream jars in vendor/ResumeParser and run on the
 * upstream's own documented classpath. See README.md ("Persistent worker") for the why.
 *
 * Per document it runs exactly what ResumeParserProgram.main() runs, in the same order:
 *
 *   1. ResumeParserProgram.parseToHTMLUsingApacheTikka(path)   upstream, private, by reflection
 *        Tika -> XHTML (pdf/doc/docx/html) or -> ".txt" (txt/rtf), written beside its input
 *   2. GATE document from the converted file, same parameters as upstream
 *      (sourceUrl, preserveOriginalContent=true, collectRepositioningInfo=true), put in a
 *      corpus, and run through upstream's code4goal.antony.resumeparser.Annie controller
 *      (loaded from GATEFiles/ANNIEResumeParser.gapp by upstream's Annie.initAnnie())
 *   3. extract(): the JSON-building block of upstream's loadGateAndAnnie(), copied verbatim
 *
 * The only structural difference from the CLI: Gate.init() and Annie.initAnnie() run once
 * at start-up instead of once per document, and the controller is reused (ordinary GATE
 * usage; ANNIE PRs and these JAPE grammars keep no per-document state). This is needed for
 * more than speed: the upstream pipeline's tie-breaking depends on JVM identity-hash order
 * (HashSet iteration in GATE), so re-loading the .gapp for every document inside one JVM
 * would make a document's output depend on which documents were processed before it.
 * Loading it once makes every output a function of its document alone.
 * loadGateAndAnnie() itself cannot be reused because it re-runs Gate.init() and re-loads
 * the .gapp on every call; hence the verbatim copy of its extraction block below.
 *
 * Also: the input is first copied into a fresh private temp directory, because step 1
 * writes "<input minus extension>.html|.txt" beside its input (for a .txt input it
 * overwrites the input file itself). System.out is redirected to stderr before any GATE
 * class loads (upstream prints progress with gate.util.Out); JSON goes to the real stdout.
 *
 *   java ... GateResumeParserWorker a.pdf [b.docx ...]   one JSON line per input
 *   java ... GateResumeParserWorker --serve              one path per stdin line, one line out
 *
 * Each line: {"ok":true,"result":{"data":<upstream JSON>,"converted":<text of the file GATE
 * parsed>}} or {"ok":false,"error":"..."}. "converted" is returned only so the adapter can
 * restore document order (upstream emits annotations in HashMap order).
 */

import static gate.Utils.stringFor;

import code4goal.antony.resumeparser.Annie;
import gate.Annotation;
import gate.AnnotationSet;
import gate.Corpus;
import gate.Document;
import gate.Factory;
import gate.FeatureMap;
import gate.Gate;
import java.io.BufferedReader;
import java.io.File;
import java.io.FileDescriptor;
import java.io.FileOutputStream;
import java.io.InputStreamReader;
import java.io.PrintStream;
import java.io.PrintWriter;
import java.io.StringWriter;
import java.lang.reflect.InvocationTargetException;
import java.lang.reflect.Method;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.Comparator;
import java.util.Iterator;
import java.util.stream.Stream;
import org.apache.commons.lang.StringUtils;
import org.json.simple.JSONArray;
import org.json.simple.JSONObject;

public class GateResumeParserWorker {
    private static PrintStream json;
    private static Method tikaConvert;
    private static Annie annie;

    public static void main(String[] args) throws Exception {
        // Must happen before gate.util.Out is loaded: it captures System.out statically.
        json = new PrintStream(new FileOutputStream(FileDescriptor.out), true, "UTF-8");
        System.setOut(System.err);

        Class<?> prog = Class.forName("code4goal.antony.resumeparser.ResumeParserProgram");
        tikaConvert = prog.getDeclaredMethod("parseToHTMLUsingApacheTikka", String.class);
        tikaConvert.setAccessible(true);

        // Same two calls loadGateAndAnnie() starts with, done once.
        Gate.init();
        annie = new Annie();
        annie.initAnnie();

        if (args.length == 1 && args[0].equals("--serve")) {
            BufferedReader in = new BufferedReader(new InputStreamReader(System.in, StandardCharsets.UTF_8));
            String line;
            while ((line = in.readLine()) != null) {
                line = line.trim();
                if (!line.isEmpty()) {
                    json.println(handle(line));
                }
            }
            return;
        }
        if (args.length == 0) {
            System.err.println("usage: GateResumeParserWorker <file> [...] | --serve");
            System.exit(2);
        }
        int failed = 0;
        for (String a : args) {
            String reply = handle(a);
            if (reply.startsWith("{\"ok\":false")) {
                failed++;
            }
            json.println(reply);
        }
        System.exit(failed == 0 ? 0 : 1);
    }

    @SuppressWarnings("unchecked")
    private static String handle(String pathStr) {
        Path tmp = null;
        Corpus corpus = null;
        Document resume = null;
        try {
            Path src = Paths.get(pathStr).toAbsolutePath();
            if (!Files.isRegularFile(src)) {
                throw new IllegalArgumentException("no such file: " + src);
            }
            tmp = Files.createTempDirectory("gate_resumeparser_");
            Path copy = tmp.resolve(src.getFileName().toString());
            Files.copy(src, copy);

            File file = (File) tikaConvert.invoke(null, copy.toString());
            if (file == null) {
                throw new IllegalArgumentException("upstream rejected the file extension: " + src.getFileName());
            }
            String convertedText = new String(Files.readAllBytes(file.toPath()), StandardCharsets.UTF_8);

            // As in upstream loadGateAndAnnie().
            corpus = Factory.newCorpus("Annie corpus");
            URL u = file.toURI().toURL();
            FeatureMap params = Factory.newFeatureMap();
            params.put("sourceUrl", u);
            params.put("preserveOriginalContent", Boolean.TRUE);
            params.put("collectRepositioningInfo", Boolean.TRUE);
            resume = (Document) Factory.createResource("gate.corpora.DocumentImpl", params);
            corpus.add(resume);
            annie.setCorpus(corpus);
            annie.execute();
            JSONObject data = extract(corpus);

            JSONObject result = new JSONObject();
            result.put("data", data);
            result.put("converted", convertedText);
            JSONObject reply = new JSONObject();
            reply.put("ok", Boolean.TRUE);
            reply.put("result", result);
            return reply.toJSONString();
        } catch (Throwable t) {
            Throwable cause = (t instanceof InvocationTargetException && t.getCause() != null) ? t.getCause() : t;
            StringWriter sw = new StringWriter();
            cause.printStackTrace(new PrintWriter(sw));
            JSONObject reply = new JSONObject();
            reply.put("ok", Boolean.FALSE);
            reply.put("error", cause.getClass().getName() + ": " + cause.getMessage() + "\n" + sw);
            return reply.toJSONString();
        } finally {
            try {
                annie.setCorpus(null);
            } catch (Throwable ignored) {
                // nothing to detach
            }
            if (resume != null) {
                Factory.deleteResource(resume);
            }
            if (corpus != null) {
                Factory.deleteResource(corpus);
            }
            deleteTree(tmp);
        }
    }

    /*
     * VERBATIM COPY of the JSON-building block of upstream
     * ResumeTransducer/src/code4goal/antony/resumeparser/ResumeParserProgram.java,
     * loadGateAndAnnie(), from "Iterator iter = corpus.iterator();" to "return parsedJSON;"
     * at the pinned commit (only the Out.prln progress messages are dropped). Do not edit.
     */
    @SuppressWarnings({"unchecked", "rawtypes"})
    static JSONObject extract(Corpus corpus) {
		Iterator iter = corpus.iterator();
		JSONObject parsedJSON = new JSONObject();
		// while (iter.hasNext()) {
		if (iter.hasNext()) { // should technically be while but I am just
								// dealing with one document
			JSONObject profileJSON = new JSONObject();
			Document doc = (Document) iter.next();
			AnnotationSet defaultAnnotSet = doc.getAnnotations();

			AnnotationSet curAnnSet;
			Iterator it;
			Annotation currAnnot;

			// Name
			curAnnSet = defaultAnnotSet.get("NameFinder");
			if (curAnnSet.iterator().hasNext()) { // only one name will be
													// found.
				currAnnot = (Annotation) curAnnSet.iterator().next();
				String gender = (String) currAnnot.getFeatures().get("gender");
				if (gender != null && gender.length() > 0) {
					profileJSON.put("gender", gender);
				}

				// Needed name Features
				JSONObject nameJson = new JSONObject();
				String[] nameFeatures = new String[] { "firstName",
						"middleName", "surname" };
				for (String feature : nameFeatures) {
					String s = (String) currAnnot.getFeatures().get(feature);
					if (s != null && s.length() > 0) {
						nameJson.put(feature, s);
					}
				}
				profileJSON.put("name", nameJson);
			} // name

			// title
			curAnnSet = defaultAnnotSet.get("TitleFinder");
			if (curAnnSet.iterator().hasNext()) { // only one title will be
													// found.
				currAnnot = (Annotation) curAnnSet.iterator().next();
				String title = stringFor(doc, currAnnot);
				if (title != null && title.length() > 0) {
					profileJSON.put("title", title);
				}
			}// title

			// email,address,phone,url
			String[] annSections = new String[] { "EmailFinder",
					"AddressFinder", "PhoneFinder", "URLFinder" };
			String[] annKeys = new String[] { "email", "address", "phone",
					"url" };
			for (short i = 0; i < annSections.length; i++) {
				String annSection = annSections[i];
				curAnnSet = defaultAnnotSet.get(annSection);
				it = curAnnSet.iterator();
				JSONArray sectionArray = new JSONArray();
				while (it.hasNext()) { // extract all values for each
										// address,email,phone etc..
					currAnnot = (Annotation) it.next();
					String s = stringFor(doc, currAnnot);
					if (s != null && s.length() > 0) {
						sectionArray.add(s);
					}
				}
				if (sectionArray.size() > 0) {
					profileJSON.put(annKeys[i], sectionArray);
				}
			}
			if (!profileJSON.isEmpty()) {
				parsedJSON.put("basics", profileJSON);
			}

			// awards,credibility,education_and_training,extracurricular,misc,skills,summary
			String[] otherSections = new String[] { "summary",
					"education_and_training", "skills", "accomplishments",
					"awards", "credibility", "extracurricular", "misc" };
			for (String otherSection : otherSections) {
				curAnnSet = defaultAnnotSet.get(otherSection);
				it = curAnnSet.iterator();
				JSONArray subSections = new JSONArray();
				while (it.hasNext()) {
					JSONObject subSection = new JSONObject();
					currAnnot = (Annotation) it.next();
					String key = (String) currAnnot.getFeatures().get(
							"sectionHeading");
					String value = stringFor(doc, currAnnot);
					if (!StringUtils.isBlank(key)
							&& !StringUtils.isBlank(value)) {
						subSection.put(key, value);
					}
					if (!subSection.isEmpty()) {
						subSections.add(subSection);
					}
				}
				if (!subSections.isEmpty()) {
					parsedJSON.put(otherSection, subSections);
				}
			}

			// work_experience
			curAnnSet = defaultAnnotSet.get("work_experience");
			it = curAnnSet.iterator();
			JSONArray workExperiences = new JSONArray();
			while (it.hasNext()) {
				JSONObject workExperience = new JSONObject();
				currAnnot = (Annotation) it.next();
				String key = (String) currAnnot.getFeatures().get(
						"sectionHeading");
				if (key.equals("work_experience_marker")) {
					// JSONObject details = new JSONObject();
					String[] annotations = new String[] { "date_start",
							"date_end", "jobtitle", "organization" };
					for (String annotation : annotations) {
						String v = (String) currAnnot.getFeatures().get(
								annotation);
						if (!StringUtils.isBlank(v)) {
							// details.put(annotation, v);
							workExperience.put(annotation, v);
						}
					}
					// if (!details.isEmpty()) {
					// workExperience.put("work_details", details);
					// }
					key = "text";

				}
				String value = stringFor(doc, currAnnot);
				if (!StringUtils.isBlank(key) && !StringUtils.isBlank(value)) {
					workExperience.put(key, value);
				}
				if (!workExperience.isEmpty()) {
					workExperiences.add(workExperience);
				}

			}
			if (!workExperiences.isEmpty()) {
				parsedJSON.put("work_experience", workExperiences);
			}

		}// if
		return parsedJSON;
    }

    private static void deleteTree(Path dir) {
        if (dir == null) {
            return;
        }
        try (Stream<Path> s = Files.walk(dir)) {
            s.sorted(Comparator.reverseOrder()).forEach(p -> p.toFile().delete());
        } catch (Exception ignored) {
            // temp dir; best effort
        }
    }
}
