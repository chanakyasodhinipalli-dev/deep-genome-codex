#!/usr/bin/env nextflow

nextflow.enable.dsl = 2

log.info """
    ============================================
     D E E P   G E N O M E   B L A S T
    ============================================
     Input FASTA  : ${params.input}
     BLAST DB     : ${params.blast_db}
     BLAST type   : ${params.blast_type}
     E-value      : ${params.evalue}
     Max targets  : ${params.max_target_seqs}
     Min identity : ${params.min_identity}%
     Min coverage : ${params.min_coverage}%
     Output dir   : ${params.outdir}
    ============================================
""".stripIndent()

if (!params.input) {
    error "Input FASTA file is required. Use --input <path>"
}

workflow {
    input_fasta = Channel.fromPath(params.input, checkIfExists: true)

    validated = validate_sequences(input_fasta)
    blast_out = run_blast(validated.valid_fasta)
    parsed    = parse_results(blast_out.blast_results, validated.sequence_count)

    parsed.json_results
        .collectFile(name: 'blast_results.json', storeDir: "${params.outdir}")

    parsed.summary
        .collectFile(name: 'blast_summary.txt', storeDir: "${params.outdir}")
}

process validate_sequences {
    label 'low_resource'
    tag "${fasta.simpleName}"
    publishDir "${params.outdir}/validated", mode: 'copy'

    input:
    path fasta

    output:
    path "validated_${fasta.simpleName}.fasta", emit: valid_fasta
    path "validation_report.json",              emit: report
    env  SEQUENCE_COUNT,                        emit: sequence_count

    script:
    """
    #!/usr/bin/env python3
    import json
    import sys
    import re
    from pathlib import Path

    input_file = "${fasta}"
    output_file = "validated_${fasta.simpleName}.fasta"
    report_file = "validation_report.json"

    sequences = []
    current_header = None
    current_seq = []
    errors = []
    warnings = []

    valid_protein = set("ACDEFGHIKLMNPQRSTVWXYZBJOUacdefghiklmnpqrstvwxyzbjou*-")
    valid_nucleotide = set("ACGTUNacgtunRYSWKMBDHVryswkmbdhv-")

    blast_type = "${params.blast_type}"
    if blast_type in ("blastp", "blastx", "tblastn"):
        valid_chars = valid_protein
        seq_type = "protein"
    else:
        valid_chars = valid_nucleotide
        seq_type = "nucleotide"

    with open(input_file, 'r') as f:
        for line_num, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            if line.startswith('>'):
                if current_header is not None:
                    seq = ''.join(current_seq)
                    if len(seq) == 0:
                        errors.append(f"Empty sequence for header: {current_header}")
                    else:
                        sequences.append((current_header, seq))
                current_header = line
                current_seq = []
            else:
                invalid_chars = set(line) - valid_chars
                if invalid_chars:
                    cleaned = ''.join(c for c in line if c in valid_chars)
                    warnings.append(
                        f"Line {line_num}: removed invalid {seq_type} characters: "
                        f"{''.join(sorted(invalid_chars))}"
                    )
                    current_seq.append(cleaned)
                else:
                    current_seq.append(line)

    if current_header is not None:
        seq = ''.join(current_seq)
        if len(seq) == 0:
            errors.append(f"Empty sequence for header: {current_header}")
        else:
            sequences.append((current_header, seq))

    if not sequences and not current_header:
        errors.append("No FASTA sequences found in input file")

    valid_sequences = []
    for header, seq in sequences:
        if len(seq) < 10:
            warnings.append(f"Short sequence ({len(seq)} residues): {header}")
        if len(seq) > 100000:
            warnings.append(f"Very long sequence ({len(seq)} residues): {header}")
        valid_sequences.append((header, seq))

    with open(output_file, 'w') as f:
        for header, seq in valid_sequences:
            f.write(f"{header}\\n")
            for i in range(0, len(seq), 80):
                f.write(f"{seq[i:i+80]}\\n")

    report = {
        "input_file": input_file,
        "sequence_type": seq_type,
        "total_sequences": len(valid_sequences),
        "errors": errors,
        "warnings": warnings,
        "status": "failed" if errors else "passed"
    }

    with open(report_file, 'w') as f:
        json.dump(report, f, indent=2)

    if errors:
        print(f"Validation FAILED: {'; '.join(errors)}", file=sys.stderr)
        sys.exit(1)

    print(f"Validated {len(valid_sequences)} {seq_type} sequences")

    with open('.env', 'w') as f:
        f.write(f"SEQUENCE_COUNT={len(valid_sequences)}")
    """
}

process run_blast {
    label 'high_resource'
    tag "${fasta.simpleName}"
    publishDir "${params.outdir}/blast", mode: 'copy'

    input:
    path fasta

    output:
    path "blast_output.xml",  emit: blast_results
    path "blast_output.tsv",  emit: blast_tabular

    script:
    """
    ${params.blast_type} \\
        -query ${fasta} \\
        -db ${params.blast_db} \\
        -evalue ${params.evalue} \\
        -max_target_seqs ${params.max_target_seqs} \\
        -num_threads ${params.num_threads} \\
        -outfmt 5 \\
        -out blast_output.xml

    ${params.blast_type} \\
        -query ${fasta} \\
        -db ${params.blast_db} \\
        -evalue ${params.evalue} \\
        -max_target_seqs ${params.max_target_seqs} \\
        -num_threads ${params.num_threads} \\
        -outfmt "6 qseqid sseqid pident length mismatch gapopen qstart qend sstart send evalue bitscore qcovs stitle" \\
        -out blast_output.tsv
    """
}

process parse_results {
    label 'low_resource'
    tag "parse"
    publishDir "${params.outdir}/parsed", mode: 'copy'

    input:
    path blast_xml
    val  sequence_count

    output:
    path "results.json", emit: json_results
    path "summary.txt",  emit: summary

    script:
    """
    #!/usr/bin/env python3
    import json
    import xml.etree.ElementTree as ET
    from pathlib import Path
    from datetime import datetime, timezone

    xml_file = "${blast_xml}"
    min_identity = ${params.min_identity}
    min_coverage = ${params.min_coverage}

    tree = ET.parse(xml_file)
    root = tree.getroot()

    blast_program = root.find('.//BlastOutput_program')
    blast_db = root.find('.//BlastOutput_db')

    results = {
        "metadata": {
            "pipeline": "deep-genome-blast",
            "version": "1.0.0",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "parameters": {
                "blast_type": "${params.blast_type}",
                "database": "${params.blast_db}",
                "evalue_threshold": ${params.evalue},
                "max_target_seqs": ${params.max_target_seqs},
                "min_identity": min_identity,
                "min_coverage": min_coverage,
            },
            "input_sequences": int("${sequence_count}") if "${sequence_count}".isdigit() else 0,
        },
        "queries": []
    }

    total_hits = 0
    filtered_hits = 0

    iterations = root.findall('.//Iteration')
    for iteration in iterations:
        query_def = iteration.findtext('Iteration_query-def', 'unknown')
        query_len = int(iteration.findtext('Iteration_query-len', '0'))

        query_result = {
            "query_id": iteration.findtext('Iteration_query-ID', ''),
            "query_definition": query_def,
            "query_length": query_len,
            "hits": []
        }

        hits = iteration.findall('.//Hit')
        for hit in hits:
            hit_id = hit.findtext('Hit_id', '')
            hit_def = hit.findtext('Hit_def', '')
            hit_accession = hit.findtext('Hit_accession', '')
            hit_len = int(hit.findtext('Hit_len', '0'))

            hsps = hit.findall('.//Hsp')
            for hsp in hsps:
                identity = int(hsp.findtext('Hsp_identity', '0'))
                align_len = int(hsp.findtext('Hsp_align-len', '1'))
                pident = (identity / align_len) * 100 if align_len > 0 else 0

                query_from = int(hsp.findtext('Hsp_query-from', '0'))
                query_to = int(hsp.findtext('Hsp_query-to', '0'))
                coverage = ((query_to - query_from + 1) / query_len) * 100 if query_len > 0 else 0

                total_hits += 1

                if pident < min_identity or coverage < min_coverage:
                    continue

                filtered_hits += 1

                hit_result = {
                    "hit_id": hit_id,
                    "hit_definition": hit_def,
                    "hit_accession": hit_accession,
                    "hit_length": hit_len,
                    "percent_identity": round(pident, 2),
                    "alignment_length": align_len,
                    "query_coverage": round(coverage, 2),
                    "evalue": float(hsp.findtext('Hsp_evalue', '0')),
                    "bit_score": float(hsp.findtext('Hsp_bit-score', '0')),
                    "mismatches": int(hsp.findtext('Hsp_gaps', '0')),
                    "query_start": query_from,
                    "query_end": query_to,
                    "subject_start": int(hsp.findtext('Hsp_hit-from', '0')),
                    "subject_end": int(hsp.findtext('Hsp_hit-to', '0')),
                }

                query_result["hits"].append(hit_result)

        query_result["hits"].sort(key=lambda x: x["bit_score"], reverse=True)
        query_result["total_hits"] = len(query_result["hits"])
        results["queries"].append(query_result)

    results["metadata"]["total_hits_before_filter"] = total_hits
    results["metadata"]["total_hits_after_filter"] = filtered_hits

    with open("results.json", 'w') as f:
        json.dump(results, f, indent=2)

    summary_lines = [
        "BLAST Search Summary",
        "=" * 50,
        f"Pipeline: deep-genome-blast v1.0.0",
        f"Date: {results['metadata']['timestamp']}",
        f"BLAST type: {results['metadata']['parameters']['blast_type']}",
        f"Database: {results['metadata']['parameters']['database']}",
        f"E-value threshold: {results['metadata']['parameters']['evalue_threshold']}",
        f"Min identity: {min_identity}%",
        f"Min coverage: {min_coverage}%",
        "",
        f"Input sequences: {results['metadata']['input_sequences']}",
        f"Total HSPs found: {total_hits}",
        f"HSPs passing filters: {filtered_hits}",
        "",
        "Per-query results:",
        "-" * 50,
    ]

    for query in results["queries"]:
        summary_lines.append(
            f"  {query['query_definition']}: "
            f"{query['total_hits']} hits"
        )
        if query["hits"]:
            best = query["hits"][0]
            summary_lines.append(
                f"    Best hit: {best['hit_definition'][:60]}... "
                f"(identity={best['percent_identity']}%, "
                f"evalue={best['evalue']:.2e})"
            )

    summary_lines.append("")
    summary_lines.append("=" * 50)

    summary_text = "\\n".join(summary_lines)
    with open("summary.txt", 'w') as f:
        f.write(summary_text)

    print(summary_text)
    """
}

workflow.onComplete {
    log.info """
    ============================================
     Pipeline completed
     Status   : ${workflow.success ? 'SUCCESS' : 'FAILED'}
     Duration : ${workflow.duration}
     Output   : ${params.outdir}
    ============================================
    """.stripIndent()
}

workflow.onError {
    log.error "Pipeline failed: ${workflow.errorMessage}"
}
