// The checks of slpkgs' main branch on Sunlight, run by the Jenkins
// Organization Folder of sunlightlinux on every branch and pull request of
// this repository that carries this file. Only main carries it: next and
// mainline-check are package trees, and the packages of next are built by
// the pipeline of sunlightlinux/ci (its Jenkinsfile, which runs
// slpkgs-build), not here.
//
// main holds documentation and the workflows' scripts, so that is what is
// checked: the links and quotes of the Markdown documents, and that every
// Python script of .github/scripts parses.
//
// The agent needs git, GNU grep and sed, and python3.

// Tells ntfy how a run ended. The topic is the secret, so the whole URL
// (https://ntfy.sh/<topic>) is the Jenkins credential "ntfy-url", a secret
// text. Without the credential, or when the message cannot be sent, the
// log says so and the result of the run stays what it was.
def ntfy(String what, String priority, String tags) {
    try {
        withCredentials([string(credentialsId: 'ntfy-url', variable: 'NTFY_URL')]) {
            withEnv(["NTFY_WHAT=${what}", "NTFY_PRIORITY=${priority}", "NTFY_TAGS=${tags}"]) {
                sh '''
                    curl -fsS -m 15 -o /dev/null \
                        -H "Title: $JOB_NAME #$BUILD_NUMBER $NTFY_WHAT" \
                        -H "Priority: $NTFY_PRIORITY" -H "Tags: $NTFY_TAGS" \
                        -H "Click: $BUILD_URL" \
                        -d "$BUILD_URL" "$NTFY_URL"
                '''
            }
        }
    } catch (err) {
        echo "ntfy: not sent (${err})"
    }
}

pipeline {
    // Either build machine: nothing here touches the slpkgs trees.
    agent { label 'sunlight || sunlight2' }

    options {
        timestamps()
        timeout(time: 10, unit: 'MINUTES')
        disableConcurrentBuilds()
        buildDiscarder(logRotator(numToKeepStr: '50'))
    }

    stages {
        stage('Documents: links, quotes') {
            steps {
                sh '.github/scripts/check-md.sh'
            }
        }

        stage('Scripts: Python parses') {
            steps {
                // ast.parse, not py_compile: nothing is written to the
                // workspace.
                sh 'python3 -c "import ast, sys; [ast.parse(open(f).read(), f) for f in sys.argv[1:]]" .github/scripts/*.py'
            }
        }
    }

    // A message when a run fails, and one when the next good run follows it.
    post {
        failure {
            script { ntfy('failed', 'high', 'x') }
        }
        fixed {
            script { ntfy('is fixed', 'default', 'white_check_mark') }
        }
    }
}
